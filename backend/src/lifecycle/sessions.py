"""Recoverable Session lifecycle over the existing retention ledger."""

from sqlalchemy import select

from src.errors import AppError
from src.lifecycle.access import content_source_sessions, is_automatic_chat_answer
from src.lifecycle.dto import dependency_digest
from src.lifecycle.graph import build_impact, require_content_idle
from src.models import Artifact, ContentLifecycle, ExecutionRun, Project, Session, Task, utcnow
from src.projects.service import lock_project
from src.serialization import serialize


async def ledger(session, identifier):
    return await session.scalar(select(ContentLifecycle).where(
        ContentLifecycle.kind == "session", ContentLifecycle.content_id == identifier,
    ))


async def state_value(session, item):
    row = await ledger(session, item.id)
    return {"state": row.state if row else "active", "revision": row.revision if row else 1,
            "session_revision": item.revision, "session_status": item.status}


async def session_impact(session, item, operation, data_dir):
    """Retain the full Project dependency evidence, but scope blockers to this Session."""
    impact = await build_impact(session, root_kind="project", root_id=item.project_id,
                                operation=operation, data_dir=data_dir)
    blockers = []
    try:
        await require_content_idle(session, "session", item, impact, allow_active_session=True)
    except AppError as error:
        if error.code != "LIFECYCLE_BUSY":
            raise
        blockers.append({"code": error.code, "kind": "session", "id": item.id, "reason": error.message})
    project = await session.get(Project, item.project_id)
    artifacts = await session.scalars(select(Artifact).join(Project, Project.id == Artifact.project_id).where(
        Project.workspace_id == project.workspace_id, Artifact.status != "accepted",
    ))
    for artifact in artifacts:
        source = await session.get(ExecutionRun, artifact.source_run_id) if artifact.source_run_id else None
        if await is_automatic_chat_answer(session, artifact):
            continue
        origins = await content_source_sessions(session, "artifact", artifact)
        task_id = artifact.task_id or (source.task_id if source else None)
        task = await session.get(Task, task_id) if task_id else None
        if task:
            origins.update(await content_source_sessions(session, "task", task))
        if item.id in origins:
            blockers.append({"code": "ARTIFACT_UNREVIEWED", "kind": "artifact", "id": artifact.id,
                             "reason": "此会话仍有未验收成果，请先审阅。"})
    impact.update(root={"kind": "session", "id": item.id, "business_status": item.status,
                        "revision": item.revision, "lifecycle_state": (await state_value(session, item))["state"]},
                  blockers=blockers)
    impact["dependency_digest"] = dependency_digest({key: value for key, value in impact.items()
                                                      if key not in {"dependency_digest", "generated_at"}})
    return impact


async def change_session_state(session, item, payload, data_dir):
    if payload.state not in {"active", "archived", "redacted"}:
        raise AppError("INPUT_INVALID", "Unsupported Session lifecycle state.", 422)
    await lock_project(session, item.project_id)
    await session.refresh(item)
    row = await ledger(session, item.id)
    current = row.state if row else "active"
    revision = row.revision if row else 1
    legacy = payload.expected_session_revision is None
    if revision != payload.expected_revision or (not legacy and item.revision != payload.expected_session_revision):
        raise AppError("VERSION_CONFLICT", "会话已改变，请重新读取后确认。", 409)
    allowed = {"active": {"archived"}, "archived": {"active", "redacted"}, "redacted": set()}
    if legacy:
        # Existing S5 callers keep their Project preview and paused-session contract.
        if row and current == payload.state:
            return {**serialize(row), **await state_value(session, item)}
        allowed = {"active": {"archived", "redacted"}}
    if payload.state not in allowed.get(current, set()):
        raise AppError("LIFECYCLE_TRANSITION_INVALID", "请先归档会话；正文隐藏后不可恢复。", 409)
    if legacy:
        impact = await build_impact(session, root_kind="project", root_id=item.project_id,
                                    operation="request_delete", data_dir=data_dir)
    else:
        impact = await session_impact(session, item,
                                      "request_delete" if payload.state == "redacted" else "archive", data_dir)
    if impact["dependency_digest"] != payload.dependency_digest:
        raise AppError("PREVIEW_STALE", "影响预览已过期，请重新读取。", 409)
    if legacy:
        await require_content_idle(session, "session", item, impact)
    elif impact["blockers"]:
        raise AppError("LIFECYCLE_BUSY", impact["blockers"][0]["reason"], 409)
    # Pause and archive in the same transaction, only after all checks passed.
    if item.status == "active" and payload.state == "archived":
        item.status = "paused"
    if not legacy:
        item.revision += 1
    if row is None:
        row = ContentLifecycle(kind="session", content_id=item.id, state=payload.state,
                               dependency_digest=payload.dependency_digest, reason=f"explicit_{payload.state}")
        session.add(row)
    else:
        row.state = payload.state
        row.revision += 1
        row.dependency_digest = payload.dependency_digest
        row.reason = f"explicit_{payload.state}"
    row.deleted_at = utcnow() if payload.state == "redacted" else None
    await session.commit()
    return {**serialize(row), **await state_value(session, item)}


async def rename_session(session, item: Session, title, expected_revision):
    await lock_project(session, item.project_id)
    await session.refresh(item)
    row = await ledger(session, item.id)
    if row and row.state == "redacted":
        raise AppError("CONTENT_LIFECYCLE_CLOSED", "此会话正文已隐藏，不能修改。", 410)
    if item.revision != expected_revision:
        raise AppError("VERSION_CONFLICT", "会话已改变，请重新读取。", 409)
    item.title = title
    item.revision += 1
    await session.commit()
    return await session_value(session, item)


async def session_value(session, item):
    """One read-only Session projection for create, detail, list and metadata edits."""
    from src.learning.activities import activity_session_metadata

    lifecycle = await state_value(session, item)
    return {**serialize(item), "lifecycle_state": lifecycle["state"], "lifecycle_revision": lifecycle["revision"],
            **await activity_session_metadata(session, item)}


async def resume_session_transition(session, item, expected_revision):
    """Validate and resume inside the caller's transaction; never selects a pointer."""
    from src.content_sharing import require_owned_space
    from src.lifecycle.access import require_content_access

    await require_owned_space(session, item.space_id, active=True)
    await require_content_access(session, "session", item, action="write")
    if item.learning_activity_id:
        from src.learning.activities import validate_target
        from src.models.learning_activity import LearningActivity

        activity = await session.get(LearningActivity, item.learning_activity_id)
        space = await require_owned_space(session, item.space_id, active=True)
        if not activity or activity.project_id != item.project_id or activity.space_id != item.space_id:
            raise AppError("ACTIVITY_SESSION_MISMATCH", "Activity binding is unavailable.", 409)
        await validate_target(session, space, activity.canonical_target, reference=True)
    if item.status == "completed":
        raise AppError("SESSION_COMPLETED", "Completed sessions remain read-only.", 409)
    if item.revision != expected_revision:
        raise AppError("VERSION_CONFLICT", "Session changed in another view.", 409)
    item.status = "active"
    item.revision += 1
