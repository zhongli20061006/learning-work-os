
import hashlib
import json
from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import Field
from sqlalchemy import func, select

from src.agents.context import freeze_context, validate_evidence_refs
from src.agents.registry import resolve_agent
from src.content_sharing import require_owned_space, retain_content
from src.database import begin_immediate, write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.lifecycle.access import public_message, require_content_access, visible_content, visible_runs
from src.materials.reference_context import (
    ReferencePolicyPut,
    preview_reference_context,
    resolve_reference_context,
    set_reference_policy,
)
from src.materials.references import SourceReferenceInput, reference_signature, verify_source_references
from src.models import (
    Assessment,
    ContextSnapshot,
    ExecutionRun,
    Message,
    Session,
    SessionAssociation,
    SessionDraft,
    SessionEvidence,
    Space,
)
from src.projects.service import InputModel, Title, lock_project, require_entity
from src.runtime.progress import attach_chat_progress
from src.runtime.queue import create_run
from src.serialization import serialize

router = APIRouter(tags=["sessions"])
REFERENCES_TARGET = "default.source_references.v1"
COMPOSER_TARGET = "default"


class SessionCreate(InputModel):
    title: Title = "新的会话"
    focus: dict | None = None


class SessionPatch(InputModel):
    title: Title | None = None
    status: str | None = None
    focus: dict | None = None
    summary: str | None = Field(default=None, max_length=20_000)
    expected_revision: int = Field(ge=1)


class MessageCreate(InputModel):
    content: str = Field(min_length=1, max_length=100_000)
    request_id: str = Field(min_length=1, max_length=100)
    expected_session_revision: int = Field(ge=1)
    expected_draft_revision: int | None = Field(default=None, ge=0)
    expected_references_revision: int | None = Field(default=None, ge=0)
    source_references: list[SourceReferenceInput] | None = Field(default=None, max_length=8)
    expected_activity_revision: int | None = Field(default=None, ge=0)
    reference_plan_token: str | None = Field(default=None, max_length=64)
    selected_reference_keys: list[str] | None = Field(default=None, max_length=10_000)
    reference_policy_revision: int | None = Field(default=None, ge=0)


class DraftPut(InputModel):
    content: str = Field(max_length=100_000)
    expected_revision: int = Field(ge=0)
    expected_references_revision: int | None = Field(default=None, ge=0)
    source_references: list[SourceReferenceInput] | None = Field(default=None, max_length=8)


class EvidencePatch(InputModel):
    assessment_ids: list[str] = Field(default_factory=list, max_length=50)
    expected_revision: int = Field(ge=1)

class ResumeInput(InputModel):
    expected_revision: int = Field(ge=1)


class ReferencesPut(InputModel):
    source_references: list[SourceReferenceInput] = Field(max_length=8)
    expected_references_revision: int = Field(ge=0)


async def _composer_row(session, session_id: str):
    return await session.scalar(select(SessionDraft).where(
        SessionDraft.session_id == session_id,
        SessionDraft.kind == "message_composer",
        SessionDraft.target_id == COMPOSER_TARGET,
    ))


async def _references_row(session, session_id: str):
    return await session.scalar(select(SessionDraft).where(
        SessionDraft.session_id == session_id,
        SessionDraft.kind == "message_composer",
        SessionDraft.target_id == REFERENCES_TARGET,
    ))


def _stored_references(row) -> list:
    if row is None:
        return []
    try:
        value = json.loads(row.content or "[]")
    except ValueError:
        return []
    return value if isinstance(value, list) else []


def _references_revision(row) -> int:
    return row.revision if row else 0


async def _composer_state(session, session_id: str) -> dict:
    draft = await _composer_row(session, session_id)
    references = await _references_row(session, session_id)
    state = serialize(draft) if draft else {
        "session_id": session_id, "kind": "message_composer",
        "target_id": COMPOSER_TARGET, "content": "", "revision": 0,
    }
    state["references"] = _stored_references(references)
    state["references_revision"] = _references_revision(references)
    return state


def _requested_signature(references: list[SourceReferenceInput] | None) -> str:
    return reference_signature([reference.model_dump() for reference in references or []])


def _message_signature(payload):
    return hashlib.sha256(json.dumps({"references": _requested_signature(payload.source_references),
        "plan_token": payload.reference_plan_token, "selected_keys": payload.selected_reference_keys,
        "policy_revision": payload.reference_policy_revision}, sort_keys=True).encode()).hexdigest()


async def _stored_signature(session, message: Message) -> str:
    snapshot = await session.get(ContextSnapshot, message.context_snapshot_id)
    resolved = (snapshot.resolved_context if snapshot else None) or {}
    return reference_signature(resolved.get("source_references") or [])


async def _message_request_matches(session, message, payload):
    snapshot = await session.get(ContextSnapshot, message.context_snapshot_id)
    signature = (snapshot.resolved_context or {}).get("message_request_signature") if snapshot else None
    return message.content == payload.content and message.role == "user" and (
        signature == _message_signature(payload) if signature else
        await _stored_signature(session, message) == _requested_signature(payload.source_references))


async def _reference_allowance(session, theme, data_dir, content=None):
    from src.agents.chat_context import chat_payload
    from src.model_gateway.service import preflight_budget

    draft = await _composer_row(session, theme.id)
    normalized = (content if content is not None else (draft.content if draft else "")).strip()
    evidence_ids = list(await session.scalars(select(SessionEvidence.assessment_id).where(
        SessionEvidence.session_id == theme.id)))
    snapshot = await freeze_context(session, theme.project_id, theme.space_id, theme.id, theme.current_focus,
        assessment_ids=evidence_ids, data_dir=data_dir, include_conversation=True,
        include_memory=(theme.current_focus or {}).get("kind") != "practice",
        verified_source_references=[], persist=False, memory_question=normalized)
    payload = await chat_payload(session, snapshot, pending_content=normalized, data_dir=data_dir)
    budget = await preflight_budget(session, "chat", payload)
    # References are JSON inside a JSON message string: escaping can double
    # their bytes. This conservative allowance never promises excess tokens.
    return max(0, budget["remaining"] // 2), budget


@router.get("/sessions/{session_id}/reference-context")
async def get_reference_context(session_id: str, request: Request, session: SessionDep):
    theme = await require_entity(session, Session, session_id)
    await require_owned_space(session, theme.space_id)
    await require_content_access(session, "session", theme)
    allowance, budget = await _reference_allowance(session, theme, Path(request.app.state.settings.data_dir))
    result = await preview_reference_context(session, theme, data_dir=Path(request.app.state.settings.data_dir),
                                              reference_budget_bytes=allowance)
    return {**result, "gateway_budget": budget}


@router.put("/sessions/{session_id}/reference-policy")
async def put_reference_policy(session_id: str, payload: ReferencePolicyPut, request: Request, session: SessionDep):
    async with write_transaction(session):
        return await _put_reference_policy(session_id, payload, request, session)


async def _put_reference_policy(session_id: str, payload: ReferencePolicyPut, request: Request, session: SessionDep):
    theme = await require_entity(session, Session, session_id)
    await require_owned_space(session, theme.space_id, active=True)
    await require_content_access(session, "session", theme, action="write")
    result = await set_reference_policy(session, theme, payload, data_dir=Path(request.app.state.settings.data_dir))
    await session.commit()
    return result


async def _write_references(session, session_id: str, payload: DraftPut, *, project_id: str,
                            space_id: str, data_dir: Path) -> None:
    """Persist the verified reference draft; never clear it without its own version."""
    row = await _references_row(session, session_id)
    current = _references_revision(row)
    if payload.source_references is None:
        return
    verified = await verify_source_references(
        session, project_id=project_id, space_id=space_id,
        references=payload.source_references, data_dir=data_dir,
    )
    if payload.expected_references_revision is None:
        if _stored_references(row):
            raise AppError("REFERENCES_CONFLICT",
                           "This draft already carries source references; reload before saving.", 409)
    elif payload.expected_references_revision != current:
        raise AppError("REFERENCES_CONFLICT", "Source references changed in another view.", 409)
    content = json.dumps(verified, ensure_ascii=False, sort_keys=True)
    if row:
        row.content = content
        row.revision += 1
    else:
        session.add(SessionDraft(session_id=session_id, kind="message_composer",
                                 target_id=REFERENCES_TARGET, content=content, revision=1))


async def _owned_session(session, identifier):
    item = await require_entity(session, Session, identifier)
    await require_owned_space(session, item.space_id)
    return item


@router.get("/sessions/{session_id}/lifecycle")
async def get_session_lifecycle(session_id: str, session: SessionDep):
    from src.lifecycle.sessions import state_value
    return await state_value(session, await _owned_session(session, session_id))


@router.get("/sessions/{session_id}/lifecycle-impact")
async def get_session_lifecycle_impact(session_id: str, request: Request, session: SessionDep, operation: str = "archive"):
    from src.lifecycle.sessions import session_impact
    return await session_impact(session, await _owned_session(session, session_id), operation, request.app.state.settings.data_dir)


async def _pack_message(session, message: Message):
    return await public_message(session, message)


async def _message_response(session, item: Message, run: ExecutionRun | None, *, draft_cleared: bool = False):
    return {
        "message": await _pack_message(session, item),
        "run": serialize(run) if run else None,
        "draft_cleared": draft_cleared,
        "draft_state": await _composer_state(session, item.session_id),
    }


@router.post("/spaces/{space_id}/sessions", status_code=201)
async def create_session(space_id: str, payload: SessionCreate, session: SessionDep):
    async with write_transaction(session):
        return await _create_session(space_id, payload, session)


async def _create_session(space_id: str, payload: SessionCreate, session: SessionDep):
    from src.lifecycle.sessions import session_value
    space = await require_owned_space(session, space_id, active=True)
    item = Session(project_id=space.project_id, space_id=space_id, title=payload.title,
                   status="active", revision=1,
                   current_focus={"kind": "space", "space_id": space_id})
    session.add(item)
    await session.flush()
    session.add(SessionAssociation(session_id=item.id, space_id=space.id))
    if payload.focus:
        snapshot = await freeze_context(session, space.project_id, space_id, item.id, payload.focus)
        item.current_focus = snapshot.focus
    await retain_content(session, "session", item)
    await session.commit()
    value = await session_value(session, item)
    return {"session": value, "focus": value["current_focus"], "drafts": [], "runs": [], "evidence": []}


@router.get("/spaces/{space_id}/sessions")
async def list_sessions(space_id: str, session: SessionDep):
    from src.lifecycle.sessions import session_value
    await require_owned_space(session, space_id)
    items = await session.scalars(select(Session).where(Session.space_id == space_id).order_by(Session.updated_at.desc()))
    result = []
    for item in await visible_content(session, "session", items):
        result.append(await session_value(session, item))
    return result


@router.get("/sessions/{session_id}")
async def get_session(session_id: str, session: SessionDep):
    from src.lifecycle.sessions import session_value
    item = await require_entity(session, Session, session_id)
    await require_owned_space(session, item.space_id)
    await require_content_access(session, "session", item)
    drafts = await session.scalars(select(SessionDraft).where(SessionDraft.session_id == item.id))
    runs = await session.scalars(select(ExecutionRun).where(ExecutionRun.session_id == item.id).order_by(ExecutionRun.created_at.desc()).limit(20))
    evidence_ids = await session.scalars(select(SessionEvidence.assessment_id).where(SessionEvidence.session_id == item.id))
    evidence = [await session.get(Assessment, aid) for aid in evidence_ids]
    value = await session_value(session, item)
    run_values = [serialize(run) for run in await visible_runs(session, runs)]
    await attach_chat_progress(session, run_values)
    return {"session": value, "focus": value["current_focus"],
            "drafts": [serialize(x) for x in drafts], "runs": run_values,
            "evidence": [serialize(x) for x in await visible_content(session, "evidence", [row for row in evidence if row])]}


@router.post("/sessions/{session_id}/resume")
async def resume_session(session_id: str, payload: ResumeInput, session: SessionDep):
    async with write_transaction(session):
        return await _resume_session(session_id, payload, session)


async def _resume_session(session_id: str, payload: ResumeInput, session: SessionDep):
    from src.lifecycle.sessions import resume_session_transition

    item = await require_entity(session, Session, session_id)
    await require_owned_space(session, item.space_id, active=True)
    await require_content_access(session, "session", item, action="write")
    await resume_session_transition(session, item, payload.expected_revision)
    await session.commit()
    return await get_session(session_id, session)


@router.patch("/sessions/{session_id}")
async def patch_session(session_id: str, payload: SessionPatch, session: SessionDep):
    async with write_transaction(session):
        return await _patch_session(session_id, payload, session)


async def _patch_session(session_id: str, payload: SessionPatch, session: SessionDep):
    item = await require_entity(session, Session, session_id)
    fields = payload.model_dump(exclude={"expected_revision"}, exclude_unset=True)
    if set(fields) == {"title"} and fields["title"] is not None:
        from src.lifecycle.sessions import rename_session
        await require_owned_space(session, item.space_id)
        return await rename_session(session, item, fields["title"], payload.expected_revision)
    await require_owned_space(session, item.space_id, active=True)
    await require_content_access(session, "session", item, action="write")
    if item.revision != payload.expected_revision:
        raise AppError("VERSION_CONFLICT", "Session changed in another view.", 409)
    if item.status == "completed":
        raise AppError("SESSION_COMPLETED", "Completed sessions are read-only.", 409)
    fields = payload.model_dump(exclude={"expected_revision"}, exclude_unset=True)
    if fields.get("status") not in (None, "active", "paused", "completed"):
        raise AppError("INPUT_INVALID", "Unsupported session status.", 422)
    if "focus" in fields:
        from src.learning.activities import validate_activity_focus

        await validate_activity_focus(session, item, fields["focus"])
        snapshot = await freeze_context(session, item.project_id, item.space_id, item.id, fields["focus"])
        fields["focus"] = snapshot.focus
    for key, value in fields.items():
        if key == "focus":
            item.current_focus = value
        else:
            setattr(item, key, value)
    item.revision += 1
    await session.commit()
    return serialize(item)


@router.get("/sessions/{session_id}/messages")
async def list_messages(session_id: str, session: SessionDep):
    item = await require_entity(session, Session, session_id)
    await require_owned_space(session, item.space_id)
    await require_content_access(session, "session", item)
    rows = await session.scalars(select(Message).where(Message.session_id == session_id).order_by(Message.seq))
    return [await _pack_message(session, row) for row in rows]


@router.post("/sessions/{session_id}/messages", status_code=201)
async def send_message(session_id: str, payload: MessageCreate, request: Request, session: SessionDep):
    await begin_immediate(session)
    item = await require_entity(session, Session, session_id)
    await require_owned_space(session, item.space_id)
    await require_content_access(session, "session", item)
    existing = await session.scalar(select(Message).where(Message.session_id == item.id, Message.request_id == payload.request_id))
    if existing:
        if not await _message_request_matches(session, existing, payload):
            raise AppError("REQUEST_ID_CONFLICT", "This request id already belongs to different message content.", 409)
        run = await session.scalar(select(ExecutionRun).where(ExecutionRun.id == existing.run_id)) if existing.run_id else None
        return await _message_response(session, existing, run)
    await require_owned_space(session, item.space_id, active=True)
    await require_content_access(session, "session", item, action="write")
    if item.status != "active":
        raise AppError("SESSION_NOT_ACTIVE", "Resume this Session before sending a message.", 409)
    if item.revision != payload.expected_session_revision:
        raise AppError("VERSION_CONFLICT", "Session focus changed; refresh it before sending.", 409)
    await lock_project(session, item.project_id)
    await session.refresh(item)
    await require_content_access(session, "session", item, action="write")
    if item.revision != payload.expected_session_revision:
        raise AppError("VERSION_CONFLICT", "Session focus changed; refresh it before sending.", 409)
    existing = await session.scalar(select(Message).where(Message.session_id == item.id, Message.request_id == payload.request_id))
    if existing:
        if not await _message_request_matches(session, existing, payload):
            raise AppError("REQUEST_ID_CONFLICT", "This request id already belongs to different message content.", 409)
        run = await session.get(ExecutionRun, existing.run_id) if existing.run_id else None
        return await _message_response(session, existing, run)
    from src.learning.activities import require_current_session

    activity = await require_current_session(session, item, payload.expected_activity_revision)
    if activity and activity.kind == "practice":
        raise AppError("PRACTICE_ASSIST_REQUIRED", "练习讨论请使用原协作入口，不能同时创建普通聊天。", 409)
    data_dir = Path(request.app.state.settings.data_dir)
    allowance, _ = await _reference_allowance(session, item, data_dir, payload.content)
    resolution = await resolve_reference_context(session, item, data_dir=data_dir,
        explicit_references=payload.source_references, plan_token=payload.reference_plan_token,
        selected_keys=payload.selected_reference_keys, expected_policy_revision=payload.reference_policy_revision,
        reference_budget_bytes=allowance)
    evidence_ids = list(await session.scalars(
        select(SessionEvidence.assessment_id).where(SessionEvidence.session_id == item.id)
    ))
    snapshot = await freeze_context(
        session, item.project_id, item.space_id, item.id, item.current_focus,
        assessment_ids=evidence_ids,
        verified_source_references=resolution.source_references,
        reference_plan=resolution.reference_plan,
        data_dir=data_dir,
        include_conversation=True,
        memory_question=payload.content,
    )
    snapshot.resolved_context = {**snapshot.resolved_context, "message_request_signature": _message_signature(payload)}
    capabilities = (await session.get(Space, item.space_id)).capabilities
    role = "coder" if "work" in capabilities and "learning" not in capabilities else "tutor"
    agent = await resolve_agent(session, role)
    seq = int(await session.scalar(select(func.coalesce(func.max(Message.seq), 0)).where(Message.session_id == item.id)) or 0) + 1
    message = Message(session_id=item.id, seq=seq, context_snapshot_id=snapshot.id,
                      request_id=payload.request_id, role="user", content=payload.content)
    session.add(message)
    await session.flush()
    from src.agents.chat_context import chat_payload
    from src.model_gateway.service import preflight_budget

    budget = await preflight_budget(session, "chat", await chat_payload(
        session, snapshot, trigger_message_id=message.id, data_dir=data_dir))
    if not budget["allowed"]:
        raise AppError("REFERENCE_CONFIRMATION_REQUIRED", "本次完整上下文超过预算，请减少引用或问题后重新确认。", 409)
    run = await create_run(session, item.project_id, "chat", {
        "session_id": item.id, "message_id": message.id, "content": payload.content,
    }, session_id=item.id, context_snapshot_id=snapshot.id, agent_definition_id=agent.id)
    message.run_id = run.id
    if "memory_coverage" in snapshot.resolved_context:
        from src.memory.audit import record_retrieval

        await record_retrieval(session, run, snapshot)
    draft_cleared = False
    if payload.expected_draft_revision is not None:
        draft = await _composer_row(session, item.id)
        current_draft_revision = draft.revision if draft else 0
        if current_draft_revision == payload.expected_draft_revision:
            if draft:
                draft.content = ""
                draft.revision += 1
            else:
                session.add(SessionDraft(
                    session_id=item.id, kind="message_composer", target_id=COMPOSER_TARGET,
                    content="", revision=1,
                ))
            draft_cleared = True
    if payload.expected_references_revision is not None:
        reference_row = await _references_row(session, item.id)
        if _references_revision(reference_row) == payload.expected_references_revision:
            if reference_row:
                reference_row.content = "[]"
                reference_row.revision += 1
            else:
                session.add(SessionDraft(
                    session_id=item.id, kind="message_composer", target_id=REFERENCES_TARGET,
                    content="[]", revision=1,
                ))
    from src.learning.resume import checkpoint_discussion

    await checkpoint_discussion(session, item)
    await session.commit()
    return await _message_response(session, message, run, draft_cleared=draft_cleared)


@router.put("/sessions/{session_id}/drafts/message_composer/default/references")
async def put_reference_draft(session_id: str, payload: ReferencesPut, request: Request,
                              session: SessionDep):
    async with write_transaction(session):
        return await _put_reference_draft(session_id, payload, request, session)


async def _put_reference_draft(session_id: str, payload: ReferencesPut, request: Request,
                               session: SessionDep):
    """Write only the source-reference part of the composer draft.

    The material library inserts here so a reference never rewrites the user's text or
    its draft revision; the composer itself keeps owning the message body.
    """
    theme = await require_entity(session, Session, session_id)
    await require_owned_space(session, theme.space_id, active=True)
    await require_content_access(session, "session", theme, action="write")
    row = await _references_row(session, session_id)
    if _references_revision(row) != payload.expected_references_revision:
        raise AppError("REFERENCES_CONFLICT", "Source references changed in another view.", 409)
    verified = await verify_source_references(
        session, project_id=theme.project_id, space_id=theme.space_id,
        references=payload.source_references,
        data_dir=Path(request.app.state.settings.data_dir),
    )
    content = json.dumps(verified, ensure_ascii=False, sort_keys=True)
    if row:
        row.content = content
        row.revision += 1
    else:
        session.add(SessionDraft(session_id=session_id, kind="message_composer",
                                 target_id=REFERENCES_TARGET, content=content, revision=1))
    await session.commit()
    return await _composer_state(session, session_id)


@router.get("/sessions/{session_id}/drafts/{kind}/{target_id}")
async def get_draft(session_id: str, kind: str, target_id: str, session: SessionDep):
    theme = await require_entity(session, Session, session_id)
    await require_owned_space(session, theme.space_id)
    await require_content_access(session, "session", theme)
    if target_id == REFERENCES_TARGET:
        raise AppError("INPUT_INVALID", "This draft target is internal to the composer.", 422)
    if kind == "message_composer" and target_id == COMPOSER_TARGET:
        return await _composer_state(session, session_id)
    item = await session.scalar(select(SessionDraft).where(SessionDraft.session_id == session_id,
                                                           SessionDraft.kind == kind, SessionDraft.target_id == target_id))
    return serialize(item) if item else {"session_id": session_id, "kind": kind, "target_id": target_id, "content": "", "revision": 0}


@router.put("/sessions/{session_id}/drafts/{kind}/{target_id}")
async def put_draft(session_id: str, kind: str, target_id: str, payload: DraftPut, request: Request,
                    session: SessionDep):
    async with write_transaction(session):
        return await _put_draft(session_id, kind, target_id, payload, request, session)


async def _put_draft(session_id: str, kind: str, target_id: str, payload: DraftPut, request: Request,
                     session: SessionDep):
    theme = await require_entity(session, Session, session_id)
    await require_owned_space(session, theme.space_id, active=True)
    await require_content_access(session, "session", theme, action="write")
    if target_id == REFERENCES_TARGET:
        raise AppError("INPUT_INVALID", "This draft target is internal to the composer.", 422)
    if kind not in {"message_composer", "practice_code"}:
        raise AppError("INPUT_INVALID", "Unsupported draft kind.", 422)
    item = await session.scalar(select(SessionDraft).where(SessionDraft.session_id == session_id,
                                                           SessionDraft.kind == kind, SessionDraft.target_id == target_id))
    current_revision = item.revision if item else 0
    if current_revision != payload.expected_revision:
        raise AppError("DRAFT_CONFLICT", "Draft changed in another view; preserve local edits and compare.", 409)
    if item:
        item.content = payload.content
        item.revision += 1
    else:
        item = SessionDraft(session_id=session_id, kind=kind, target_id=target_id,
                            content=payload.content, revision=1)
        session.add(item)
    composer = kind == "message_composer" and target_id == COMPOSER_TARGET
    if composer:
        await _write_references(session, session_id, payload, project_id=theme.project_id,
                                space_id=theme.space_id,
                                data_dir=Path(request.app.state.settings.data_dir))
    await session.commit()
    return await _composer_state(session, session_id) if composer else serialize(item)


@router.patch("/sessions/{session_id}/evidence")
async def replace_evidence(session_id: str, payload: EvidencePatch, session: SessionDep):
    async with write_transaction(session):
        return await _replace_evidence(session_id, payload, session)


async def _replace_evidence(session_id: str, payload: EvidencePatch, session: SessionDep):
    item = await require_entity(session, Session, session_id)
    await require_owned_space(session, item.space_id, active=True)
    await require_content_access(session, "session", item, action="write")
    if item.revision != payload.expected_revision:
        raise AppError("VERSION_CONFLICT", "Session evidence changed in another view.", 409)
    wanted = list(dict.fromkeys(payload.assessment_ids))
    current = list(await session.scalars(select(SessionEvidence.assessment_id).where(SessionEvidence.session_id == item.id)))
    if set(current) == set(wanted):
        await session.commit()
        return serialize(item)
    refs = await validate_evidence_refs(session, item.project_id, wanted)
    valid_ids = {ref["assessment_id"] for ref in refs}
    if valid_ids != set(wanted):
        raise AppError("CONTEXT_UNAVAILABLE", "Selected evidence is unavailable or not approved.", 409)
    await session.execute(SessionEvidence.__table__.delete().where(SessionEvidence.session_id == item.id))
    session.add_all([SessionEvidence(session_id=item.id, assessment_id=assessment_id) for assessment_id in wanted])
    item.revision += 1
    await session.commit()
    return serialize(item)
