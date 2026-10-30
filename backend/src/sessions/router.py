
from fastapi import APIRouter, Request
from pydantic import Field
from sqlalchemy import func, select

from src.agents.context import freeze_context, validate_evidence_refs
from src.agents.registry import resolve_agent
from src.content_sharing import require_owned_space, retain_content
from src.dependencies import SessionDep
from src.errors import AppError
from src.lifecycle.access import public_message, require_content_access, visible_content, visible_runs
from src.models import (
    Assessment,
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


class DraftPut(InputModel):
    content: str = Field(max_length=100_000)
    expected_revision: int = Field(ge=0)


class EvidencePatch(InputModel):
    assessment_ids: list[str] = Field(default_factory=list, max_length=50)
    expected_revision: int = Field(ge=1)


class ResumeInput(InputModel):
    expected_revision: int = Field(ge=1)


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
    draft = await session.scalar(select(SessionDraft).where(
        SessionDraft.session_id == item.session_id,
        SessionDraft.kind == "message_composer",
        SessionDraft.target_id == "default",
    ))
    draft_state = serialize(draft) if draft else {
        "session_id": item.session_id, "kind": "message_composer",
        "target_id": "default", "content": "", "revision": 0,
    }
    return {
        "message": await _pack_message(session, item),
        "run": serialize(run) if run else None,
        "draft_cleared": draft_cleared,
        "draft_state": draft_state,
    }


@router.post("/spaces/{space_id}/sessions", status_code=201)
async def create_session(space_id: str, payload: SessionCreate, session: SessionDep):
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
    item = await require_entity(session, Session, session_id)
    await require_owned_space(session, item.space_id, active=True)
    await require_content_access(session, "session", item, action="write")
    if item.status == "completed":
        raise AppError("SESSION_COMPLETED", "Completed sessions remain read-only.", 409)
    if item.revision != payload.expected_revision:
        raise AppError("VERSION_CONFLICT", "Session changed in another view.", 409)
    item.status = "active"
    item.revision += 1
    await session.commit()
    return await get_session(session_id, session)


@router.patch("/sessions/{session_id}")
async def patch_session(session_id: str, payload: SessionPatch, session: SessionDep):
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
async def send_message(session_id: str, payload: MessageCreate, session: SessionDep):
    item = await require_entity(session, Session, session_id)
    await require_owned_space(session, item.space_id, active=True)
    await require_content_access(session, "session", item, action="write")
    existing = await session.scalar(select(Message).where(Message.session_id == item.id, Message.request_id == payload.request_id))
    if existing:
        if existing.content != payload.content or existing.role != "user":
            raise AppError("REQUEST_ID_CONFLICT", "This request id already belongs to different message content.", 409)
        run = await session.scalar(select(ExecutionRun).where(ExecutionRun.id == existing.run_id)) if existing.run_id else None
        return await _message_response(session, existing, run)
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
        if existing.content != payload.content or existing.role != "user":
            raise AppError("REQUEST_ID_CONFLICT", "This request id already belongs to different message content.", 409)
        run = await session.get(ExecutionRun, existing.run_id) if existing.run_id else None
        return await _message_response(session, existing, run)
    evidence_ids = list(await session.scalars(
        select(SessionEvidence.assessment_id).where(SessionEvidence.session_id == item.id)
    ))
    snapshot = await freeze_context(
        session, item.project_id, item.space_id, item.id, item.current_focus,
        assessment_ids=evidence_ids,
    )
    capabilities = (await session.get(Space, item.space_id)).capabilities
    role = "coder" if "work" in capabilities and "learning" not in capabilities else "tutor"
    agent = await resolve_agent(session, role)
    seq = int(await session.scalar(select(func.coalesce(func.max(Message.seq), 0)).where(Message.session_id == item.id)) or 0) + 1
    message = Message(session_id=item.id, seq=seq, context_snapshot_id=snapshot.id,
                      request_id=payload.request_id, role="user", content=payload.content)
    session.add(message)
    await session.flush()
    run = await create_run(session, item.project_id, "chat", {
        "session_id": item.id, "message_id": message.id, "content": payload.content,
    }, session_id=item.id, context_snapshot_id=snapshot.id, agent_definition_id=agent.id)
    message.run_id = run.id
    draft_cleared = False
    if payload.expected_draft_revision is not None:
        draft = await session.scalar(select(SessionDraft).where(
            SessionDraft.session_id == item.id,
            SessionDraft.kind == "message_composer",
            SessionDraft.target_id == "default",
        ))
        current_draft_revision = draft.revision if draft else 0
        if current_draft_revision == payload.expected_draft_revision:
            if draft:
                draft.content = ""
                draft.revision += 1
            else:
                draft = SessionDraft(
                    session_id=item.id, kind="message_composer", target_id="default",
                    content="", revision=1,
                )
                session.add(draft)
            draft_cleared = True
    await session.commit()
    return await _message_response(session, message, run, draft_cleared=draft_cleared)


@router.get("/sessions/{session_id}/drafts/{kind}/{target_id}")
async def get_draft(session_id: str, kind: str, target_id: str, session: SessionDep):
    theme = await require_entity(session, Session, session_id)
    await require_owned_space(session, theme.space_id)
    await require_content_access(session, "session", theme)
    item = await session.scalar(select(SessionDraft).where(SessionDraft.session_id == session_id,
                                                           SessionDraft.kind == kind, SessionDraft.target_id == target_id))
    return serialize(item) if item else {"session_id": session_id, "kind": kind, "target_id": target_id, "content": "", "revision": 0}


@router.put("/sessions/{session_id}/drafts/{kind}/{target_id}")
async def put_draft(session_id: str, kind: str, target_id: str, payload: DraftPut, session: SessionDep):
    theme = await require_entity(session, Session, session_id)
    await require_owned_space(session, theme.space_id, active=True)
    await require_content_access(session, "session", theme, action="write")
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
    await session.commit()
    return serialize(item)


@router.patch("/sessions/{session_id}/evidence")
async def replace_evidence(session_id: str, payload: EvidencePatch, session: SessionDep):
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
