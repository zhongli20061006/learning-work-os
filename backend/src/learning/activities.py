"""Learning owns activity identities, explicit pointer changes and atomic receipts."""

import hashlib
import json

from sqlalchemy import or_, select, update

from src.agents.context import freeze_context
from src.content_sharing import require_owned_space, retain_content
from src.database import write_transaction
from src.errors import AppError
from src.learning.activity_contracts import ActivitySessionInput
from src.lifecycle.access import require_content_access, require_run_access, visible_content
from src.lifecycle.sessions import resume_session_transition, session_value
from src.models import (
    ExecutionRun,
    GraphVersionNode,
    LearningActivity,
    LearningActivityCurrent,
    LearningActivityRequest,
    LearningGraph,
    LearningGraphVersion,
    LearningNode,
    LearningNodeRevision,
    Material,
    Practice,
    Project,
    Session,
    SessionAssociation,
    Space,
    SpaceMaterial,
    new_id,
)
from src.projects.service import lock_project
from src.serialization import normalize_focus, serialize

TRANSFER_ORIGIN = "transfer-origin"


def _hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def canonical_target(target):
    value = target.model_dump(exclude_none=True) if hasattr(target, "model_dump") else dict(target)
    return {key: field for key, field in value.items() if key not in {"space_id", "title"}}


async def _owned_space_read(session, space_id, *, active=False):
    """A lookup must not repair identity, agents or any other metadata."""
    from src.identity.service import get_default_workspace

    space = await session.get(Space, space_id)
    project = await session.get(Project, space.project_id) if space else None
    workspace = await get_default_workspace(session)
    if not space or not project or not workspace or project.workspace_id != workspace.id:
        raise AppError("NOT_FOUND", "Space was not found.", 404)
    if active and (space.status != "active" or space.lifecycle_state != "active"
                   or project.status != "active" or project.lifecycle_state != "active"):
        raise AppError("CONTEXT_UNAVAILABLE", "This Space or Project is not active.", 409)
    return space


async def validate_target(session, space, target, *, reference=False):
    """Prove exact ownership and source availability without creating any rows."""
    data = target.model_dump(exclude_none=True) if hasattr(target, "model_dump") else dict(target)
    if data.get("space_id", space.id) != space.id:
        raise AppError("CONTEXT_UNAVAILABLE", "Activity target belongs to a different Space.", 409)
    kind = data["kind"]
    required = {"node": "learning", "practice": "learning", "material": "reading"}.get(kind)
    capabilities = space.capabilities or []
    if (required and required not in capabilities) or (kind == "exploration" and not {"learning", "reading"} & set(capabilities)):
        raise AppError("SPACE_CAPABILITY_REQUIRED", "This Space does not support the selected activity.", 409)
    access = "reference" if reference else "read"
    title = data.get("title", "探索讨论")
    if kind == "node":
        version = await session.get(LearningGraphVersion, data["graph_version_id"])
        graph = await session.get(LearningGraph, version.graph_id) if version else None
        member = await session.scalar(select(GraphVersionNode).where(
            GraphVersionNode.graph_version_id == data["graph_version_id"], GraphVersionNode.node_id == data["node_id"]))
        revision = await session.get(LearningNodeRevision, data["node_revision_id"])
        node = await session.get(LearningNode, data["node_id"])
        project = await session.get(Project, space.project_id)
        if (not version or version.status != "confirmed" or not graph or graph.space_id != space.id
                or not member or member.node_revision_id != data["node_revision_id"]
                or not revision or revision.node_id != data["node_id"]
                or not node or node.project_id != space.project_id or node.graph_id != graph.id
                or not project or graph.workspace_id != project.workspace_id):
            raise AppError("CONTEXT_UNAVAILABLE", "Learning node is not in this exact confirmed Space version.", 409)
        from src.learning.planning import require_planning_version_access
        await require_content_access(session, "graph", graph, action=access)
        await require_planning_version_access(session, version, reference=reference)
        title = revision.title
    elif kind == "practice":
        practice = await session.get(Practice, data["practice_id"])
        if not practice or practice.project_id != space.project_id or practice.space_id != space.id:
            raise AppError("CONTEXT_UNAVAILABLE", "Practice does not belong to this Space.", 409)
        await require_content_access(session, "practice", practice, action=access)
        if practice.source_run_id:
            run = await session.get(ExecutionRun, practice.source_run_id)
            if not run:
                raise AppError("CONTEXT_UNAVAILABLE", "Practice source is unavailable.", 409)
            await require_run_access(session, run, action=access)
        title = practice.title
    elif kind == "material":
        material = await session.get(Material, data["material_id"])
        linked = await session.scalar(select(SpaceMaterial.id).where(
            SpaceMaterial.space_id == space.id, SpaceMaterial.material_id == data["material_id"]))
        if not material or material.project_id != space.project_id or not linked:
            raise AppError("CONTEXT_UNAVAILABLE", "Material does not belong to this reading Space.", 409)
        await require_content_access(session, "material", material, action=access)
        from src.materials.access import require_document
        from src.materials.library import is_uploaded
        if is_uploaded(material):
            await require_document(session, material)
        title = material.title
    elif kind == "exploration":
        if data.get("exploration_id"):
            known = await _find(session, space.id, canonical_target(data))
            if known is None:
                raise AppError("NOT_FOUND", "Exploration identity was not started in this Space.", 404)
            title = known.title
    return canonical_target(data), title


async def _find(session, space_id, target):
    return await session.scalar(select(LearningActivity).where(
        LearningActivity.space_id == space_id, LearningActivity.activity_key == _hash(target)))


def target_focus(target, space_id):
    """Return source identity only; uploaded whole materials never invent a path."""
    if target["kind"] == "exploration":
        return {"kind": "space", "space_id": space_id}
    return {**target, "space_id": space_id}


async def _actions(session, space, activity, pointer, theme):
    actions = ["select_existing"] if activity else []
    try:
        await _owned_space_read(session, space.id, active=True)
        if activity:
            await validate_target(session, space, activity.canonical_target, reference=True)
        if theme:
            # Reference is read-only, unlike the write gate which acquires the Project lock.
            await require_content_access(session, "session", theme, action="reference")
    except AppError:
        return actions
    actions.extend(["reuse_or_start", "new_round"])
    if theme and theme.status != "completed":
        actions.append("continue_existing")
    if theme and theme.status == "active" and pointer and pointer.current_session_id == theme.id:
        actions.append("send")
    return actions


def _activity_view(value, activity, pointer):
    if value["learning_activity_id"] == activity.id:
        return value
    return {**value, "activity_target": activity.canonical_target,
            "activity_revision": pointer.revision if pointer else 0,
            "current_session_id": pointer.current_session_id if pointer else None,
            "is_current_activity_session": False, "legal_actions": []}


async def _pack(session, space, activity, theme_id=None, *, replayed=False, omit_closed_current=False):
    pointer = await session.get(LearningActivityCurrent, activity.id, populate_existing=True) if activity else None
    current_id = pointer.current_session_id if pointer else None
    theme = await session.get(Session, theme_id or current_id) if (theme_id or current_id) else None
    closed_current = False
    if theme:
        try:
            await require_content_access(session, "session", theme)
        except AppError as error:
            if not omit_closed_current or theme_id is not None or error.code != "CONTENT_LIFECYCLE_CLOSED":
                raise
            # A read-only activity lookup retains the pointer, never substitutes a
            # historical Session. Explicit selections and receipt replays still fail.
            theme = None
            closed_current = True
    history = []
    if activity:
        transferred = select(LearningActivityRequest.session_id).where(
            LearningActivityRequest.space_id == space.id, LearningActivityRequest.activity_id == activity.id,
            LearningActivityRequest.operation == TRANSFER_ORIGIN)
        history = list(await session.scalars(select(Session).where(
            Session.space_id == space.id, Session.project_id == space.project_id,
            or_(Session.learning_activity_id == activity.id, Session.id.in_(transferred)),
        ).order_by(Session.created_at, Session.id)))
        if theme and theme.learning_activity_id != activity.id and not any(row.id == theme.id for row in history):
            raise AppError("ACTIVITY_SESSION_MISMATCH", "Selected Session does not belong to this activity.", 409)
    history = await visible_content(session, "session", history)
    active_theme = theme if not activity or not theme or theme.learning_activity_id == activity.id else None
    actions = await _actions(session, space, activity, pointer, active_theme)
    if closed_current:
        actions = [action for action in actions if action != "reuse_or_start"]
    return {"activity": serialize(activity) if activity else None,
            "session": _activity_view(await session_value(session, theme), activity, pointer) if theme else None,
            "current_session_id": current_id, "revision": pointer.revision if pointer else 0,
            "history": [_activity_view(await session_value(session, row), activity, pointer) for row in history],
            "legal_actions": actions, "replayed": replayed}


async def get_current_activity(session, space_id, target):
    space = await _owned_space_read(session, space_id)
    canonical, _title = await validate_target(session, space, target)
    activity = await _find(session, space_id, canonical)
    return await _pack(session, space, activity, omit_closed_current=True)


async def _advance(session, pointer, theme_id, expected):
    if pointer is None:
        raise AppError("ACTIVITY_CONFLICT", "Activity pointer is unavailable.", 409)
    result = await session.execute(update(LearningActivityCurrent).where(
        LearningActivityCurrent.activity_id == pointer.activity_id,
        LearningActivityCurrent.revision == expected).values(current_session_id=theme_id, revision=expected + 1))
    if result.rowcount != 1:
        raise AppError("ACTIVITY_CONFLICT", "Activity changed in another view; reload before choosing.", 409)
    await session.refresh(pointer)


async def choose_activity_session(session, space_id, payload: ActivitySessionInput, *, data_dir=None):
    """One atomic explicit action: identity, optional resume, pointer and receipt."""
    async with write_transaction(session):
        return await _choose_activity_session(session, space_id, payload, data_dir=data_dir)


async def _choose_activity_session(session, space_id, payload: ActivitySessionInput, *, data_dir=None):
    try:
        space = await require_owned_space(session, space_id, active=True)
        await lock_project(session, space.project_id)
        await session.refresh(space)
        await require_owned_space(session, space_id, active=True)
        receipt = await session.scalar(select(LearningActivityRequest).where(
            LearningActivityRequest.space_id == space_id, LearningActivityRequest.operation == "sessions",
            LearningActivityRequest.request_id == payload.request_id))
        # Omitted space_id and the same explicit route space are one canonical intent.
        signature = payload.model_dump(exclude_none=True)
        signature["target"] = {key: value for key, value in signature["target"].items() if key != "space_id"}
        if payload.target.space_id is not None and payload.target.space_id != space_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Activity belongs to another Space.", 409)
        digest = _hash(signature)
        if receipt:
            if receipt.request_hash != digest:
                raise AppError("IDEMPOTENCY_CONFLICT", "同一 request_id 不能绑定不同活动请求。", 409)
            activity = await session.get(LearningActivity, receipt.activity_id)
            await validate_target(session, space, activity.canonical_target)
            result = await _pack(session, space, activity, receipt.session_id, replayed=True)
            await session.rollback()  # Replay must not persist the Project lock timestamp.
            return result
        canonical, title = await validate_target(session, space, payload.target, reference=True)
        activity = await _find(session, space_id, canonical)
        pointer = await session.get(LearningActivityCurrent, activity.id, populate_existing=True) if activity else None
        revision = pointer.revision if pointer else 0
        if revision != payload.expected_activity_revision:
            raise AppError("ACTIVITY_CONFLICT", f"Activity changed in another view; latest revision: {revision}.", 409)
        if activity is None:
            if payload.mode in {"select_existing", "continue_existing"}:
                raise AppError("ACTIVITY_CONFLICT", "Start an activity before selecting a discussion.", 409)
            if canonical["kind"] == "exploration":
                canonical["exploration_id"] = new_id()
            activity = LearningActivity(project_id=space.project_id, space_id=space_id, kind=canonical["kind"],
                canonical_target=canonical, activity_key=_hash(canonical), title=title[:200])
            session.add(activity)
            await session.flush()
        if payload.mode in {"select_existing", "continue_existing"}:
            theme = await session.get(Session, payload.session_id, populate_existing=True)
            if (not theme or theme.learning_activity_id != activity.id or theme.space_id != space_id
                    or theme.project_id != space.project_id):
                raise AppError("ACTIVITY_SESSION_MISMATCH", "Selected Session does not belong to this activity.", 409)
            await require_content_access(session, "session", theme, action="reference")
            if theme.revision != payload.expected_session_revision:
                raise AppError("VERSION_CONFLICT", "Session changed in another view.", 409)
            if payload.mode == "continue_existing":
                if theme.status == "completed":
                    raise AppError("SESSION_COMPLETED", "Completed sessions remain read-only.", 409)
                if theme.status == "paused":
                    await resume_session_transition(session, theme, payload.expected_session_revision)
                    await session.flush()
            await _advance(session, pointer, theme.id, revision)
        elif payload.mode == "reuse_or_start" and pointer and pointer.current_session_id:
            theme = await session.get(Session, pointer.current_session_id)
            await require_content_access(session, "session", theme, action="reference")
        else:
            theme = Session(project_id=space.project_id, space_id=space_id, learning_activity_id=activity.id,
                title=activity.title, status="active", revision=1, current_focus=target_focus(canonical, space_id))
            session.add(theme)
            await session.flush()
            session.add(SessionAssociation(session_id=theme.id, space_id=space_id))
            await retain_content(session, "session", theme)
            snapshot = await freeze_context(session, space.project_id, space_id, theme.id, theme.current_focus)
            theme.current_focus = snapshot.focus
            if payload.handoff:
                from src.learning.handoffs import adopt_handoff

                await adopt_handoff(session, space, theme, canonical, payload.handoff, data_dir=data_dir)
            if pointer:
                await _advance(session, pointer, theme.id, revision)
            else:
                pointer = LearningActivityCurrent(activity_id=activity.id, current_session_id=theme.id, revision=1)
                session.add(pointer)
        session.add(LearningActivityRequest(space_id=space_id, operation="sessions", request_id=payload.request_id,
            request_hash=digest, activity_id=activity.id, session_id=theme.id))
        if payload.mode != "select_existing":
            from src.learning.resume import checkpoint_discussion

            await checkpoint_discussion(session, theme)
        await session.flush()
        result = await _pack(session, space, activity, theme.id)
        await session.commit()
        return result
    except BaseException:
        await session.rollback()
        raise


async def require_current_session(session, theme, expected_activity_revision=None):
    """New sends only; submitted Runs must never call this on completion."""
    if theme.learning_activity_id is None:
        return None
    await require_content_access(session, "session", theme, action="write")
    space = await require_owned_space(session, theme.space_id, active=True)
    activity = await session.get(LearningActivity, theme.learning_activity_id)
    if not activity or activity.space_id != theme.space_id or activity.project_id != theme.project_id:
        raise AppError("ACTIVITY_SESSION_MISMATCH", "Activity binding is unavailable.", 409)
    await validate_target(session, space, activity.canonical_target, reference=True)
    pointer = await session.get(LearningActivityCurrent, activity.id, populate_existing=True)
    if not pointer or pointer.current_session_id != theme.id:
        raise AppError("ACTIVITY_NOT_CURRENT", "This is a historical discussion; explicitly continue it first.", 409)
    if expected_activity_revision is None or pointer.revision != expected_activity_revision:
        raise AppError("ACTIVITY_CONFLICT", "Activity changed; refresh before sending.", 409)
    if theme.status != "active":
        raise AppError("SESSION_NOT_ACTIVE", "Resume this discussion explicitly before sending.", 409)
    return activity


async def validate_activity_focus(session, theme, focus):
    """Changing a locator cannot cross or rebind an activity or grant send access."""
    if theme.learning_activity_id is None:
        return
    activity = await session.get(LearningActivity, theme.learning_activity_id)
    if not activity or activity.space_id != theme.space_id or activity.project_id != theme.project_id:
        raise AppError("ACTIVITY_SESSION_MISMATCH", "Activity binding is unavailable.", 409)
    value = normalize_focus(focus)
    expected = target_focus(activity.canonical_target, theme.space_id)
    if any(value.get(key, theme.space_id if key == "space_id" else None) != field for key, field in expected.items()):
        raise AppError("ACTIVITY_FOCUS_MISMATCH", "Focus cannot move this discussion into a different activity.", 409)


async def activity_session_metadata(session, theme):
    """Shared read-only projection for exact Session URLs and activity history."""
    if theme.learning_activity_id is None:
        return {"activity_target": None, "activity_revision": None, "current_session_id": None,
                "is_current_activity_session": False, "legal_actions": []}
    activity = await session.get(LearningActivity, theme.learning_activity_id)
    space = await _owned_space_read(session, theme.space_id)
    if not activity or activity.space_id != space.id or activity.project_id != theme.project_id:
        raise AppError("ACTIVITY_SESSION_MISMATCH", "Activity binding is unavailable.", 409)
    pointer = await session.get(LearningActivityCurrent, activity.id, populate_existing=True)
    current_id = pointer.current_session_id if pointer else None
    value = {"activity_target": activity.canonical_target,
             "activity_revision": pointer.revision if pointer else 0, "current_session_id": current_id,
             "is_current_activity_session": current_id == theme.id,
             "legal_actions": await _actions(session, space, activity, pointer, theme)}
    if activity.kind == "node":
        origins = await session.scalars(select(LearningActivity.canonical_target).join(LearningActivityRequest).where(
            LearningActivityRequest.operation == TRANSFER_ORIGIN, LearningActivityRequest.session_id == theme.id,
            LearningActivityRequest.space_id == space.id, LearningActivity.space_id == space.id,
            LearningActivity.project_id == space.project_id, LearningActivity.kind == "node",
        ).order_by(LearningActivityRequest.created_at, LearningActivityRequest.id))
        prior = []
        for origin in origins:
            try:
                await validate_target(session, space, origin)
            except AppError as exc:
                if exc.status not in {404, 409, 410}:
                    raise
                continue
            prior.append(origin)
        if prior:
            value["prior_activity_targets"] = prior
    return value
