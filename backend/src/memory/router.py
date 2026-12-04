"""Memory Store admission, atomic writes, receipts, and management projections."""

import json
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import or_, select

from src.content_sharing import require_owned_project, require_owned_space
from src.database import write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.identity.service import get_default_workspace
from src.lifecycle.access import require_content_access
from src.memory.audit import append_event, audit_page
from src.memory.contracts import CandidateCreate, Decision, MemoryConfirmation, MemoryPatch
from src.memory.service import MemoryLease
from src.memory.sources import build_message_source, content_hash, validate_memory_sources
from src.models import LearningNode, MemoryCandidate, MemoryEntry, MemoryOperationRequest, Session, utcnow
from src.projects.service import lock_project, require_entity
from src.serialization import serialize

router = APIRouter(tags=["memory"])


def _revision(row, expected):
    if row.revision != expected:
        raise AppError("VERSION_CONFLICT", "记忆版本已变化，请重新读取后再确认。", 409)


def _content(value):
    if not value.strip():
        raise AppError("INVALID_INPUT", "记忆正文不能为空。", 422)
    return value.strip()


async def _receipt(session, workspace, operation, request_id, target, payload):
    signature = content_hash(json.dumps([target, payload], ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    previous = await session.scalar(select(MemoryOperationRequest).where(
        MemoryOperationRequest.workspace_id == workspace.id, MemoryOperationRequest.operation == operation,
        MemoryOperationRequest.request_id == request_id))
    if previous and previous.request_hash != signature:
        raise AppError("IDEMPOTENCY_CONFLICT", "同一请求不能用于不同的记忆操作。", 409)
    return previous, signature


def _record(session, workspace, operation, request_id, signature, row):
    session.add(MemoryOperationRequest(workspace_id=workspace.id, operation=operation, request_id=request_id,
        request_hash=signature, result_refs={"id": row.id, "revision": row.revision}))


async def _owned_entry(session, identifier, *, active=False):
    entry = await require_entity(session, MemoryEntry, identifier)
    workspace = await get_default_workspace(session)
    if not workspace or entry.workspace_id != workspace.id:
        raise AppError("NOT_FOUND", "记忆不存在。", 404)
    if entry.layer == "personal":
        if entry.user_id != workspace.owner_user_id:
            raise AppError("NOT_FOUND", "记忆不存在。", 404)
    elif entry.project_id:
        await require_owned_project(session, entry.project_id, active=active)
    else:
        raise AppError("NOT_FOUND", "记忆不存在。", 404)
    return entry, workspace


async def memory_value(session, entry, *, data_dir=None):
    value = serialize(entry)
    try:
        await validate_memory_sources(session, entry, data_dir=data_dir)
        available = not entry.deleted and entry.status == "confirmed"
    except AppError:
        available = False
    if not available:
        value.update(content="", history=[], origin={})
    value["source_available"] = available
    return value


async def _candidate_value(session, candidate, *, data_dir=None):
    value = serialize(candidate)
    if candidate.status == "confirmed":
        entry = await session.get(MemoryEntry, candidate.memory_entry_id) if candidate.memory_entry_id else None
        value["content"] = (await memory_value(session, entry, data_dir=data_dir))["content"] if entry else ""
    return value


async def _scope(session, project_id, candidate):
    if candidate.context_space_id:
        space = await require_owned_space(session, candidate.context_space_id, active=True)
        if space.project_id != project_id:
            raise AppError("CONTEXT_UNAVAILABLE", "主题记忆必须属于当前项目的空间。", 409)
    if candidate.layer == "session":
        theme = await session.get(Session, candidate.session_id) if candidate.session_id else None
        if not theme or theme.project_id != project_id:
            raise AppError("CONTEXT_UNAVAILABLE", "会话记忆必须属于当前项目。", 409)
        space = await require_owned_space(session, theme.space_id, active=True)
        if space.project_id != project_id:
            raise AppError("CONTEXT_UNAVAILABLE", "会话空间不属于当前项目。", 409)
        await require_content_access(session, "session", theme, action="reference")
    if candidate.layer == "learning":
        node = await session.get(LearningNode, candidate.node_id) if candidate.node_id else None
        if not node or node.project_id != project_id:
            raise AppError("CONTEXT_UNAVAILABLE", "学习记忆必须属于当前项目的节点。", 409)


async def _confirm(session, candidate, workspace, operation, request_id):
    personal = candidate.layer == "personal"
    entry = MemoryEntry(project_id=None if personal else candidate.project_id,
        user_id=workspace.owner_user_id if personal else None, workspace_id=workspace.id,
        session_id=candidate.session_id, node_id=candidate.node_id, context_space_id=candidate.context_space_id,
        layer=candidate.layer, content=candidate.content, source=candidate.source, origin=candidate.origin,
        confidence=candidate.confidence, candidate_id=candidate.id, source_refs=candidate.source_refs,
        content_sha256=content_hash(candidate.content), index_generation=1)
    session.add(entry)
    await session.flush()
    prior = candidate.revision
    candidate.status = "confirmed"
    candidate.revision += 1
    candidate.memory_entry_id = entry.id
    append_event(session, candidate, workspace=workspace, operation=operation, request_id=request_id,
                 action="confirm", from_revision=prior, entry_id=entry.id)
    candidate.content, candidate.source, candidate.origin = "", "confirmed", {}
    return entry


@router.post("/projects/{project_id}/memory-candidates", status_code=201)
async def create_candidate(project_id: str, payload: CandidateCreate, session: SessionDep, request: Request):
    async with MemoryLease(session.bind), write_transaction(session):
        await require_owned_project(session, project_id, active=True)
        workspace = await get_default_workspace(session)
        operation = "create"
        previous, signature = await _receipt(session, workspace, operation, payload.request_id, project_id,
                                             payload.model_dump(exclude={"request_id"}))
        if previous:
            row = await require_entity(session, MemoryCandidate, previous.result_refs["id"])
            return await _candidate_value(session, row, data_dir=request.app.state.settings.data_dir)
        await _scope(session, project_id, payload)
        row = MemoryCandidate(project_id=project_id, workspace_id=workspace.id,
            user_id=workspace.owner_user_id if payload.layer == "personal" else None,
            context_space_id=payload.context_space_id, session_id=payload.session_id, node_id=payload.node_id,
            layer=payload.layer, content=_content(payload.content), source=payload.source,
            origin={"source": payload.source}, confidence=payload.confidence)
        session.add(row)
        await session.flush()
        append_event(session, row, workspace=workspace, operation=operation, request_id=payload.request_id, action="create")
        _record(session, workspace, operation, payload.request_id, signature, row)
        return serialize(row)


@router.get("/projects/{project_id}/memory-candidates")
async def list_candidates(project_id: str, session: SessionDep, request: Request):
    await require_owned_project(session, project_id)
    rows = list(await session.scalars(select(MemoryCandidate).where(MemoryCandidate.project_id == project_id)
                                     .order_by(MemoryCandidate.created_at.desc())))
    return [await _candidate_value(session, row, data_dir=request.app.state.settings.data_dir) for row in rows]


@router.get("/projects/{project_id}/memory")
async def list_memory(project_id: str, session: SessionDep, request: Request,
                      context_space_id: Annotated[str | None, Query(max_length=36)] = None):
    await require_owned_project(session, project_id)
    workspace = await get_default_workspace(session)
    query = select(MemoryEntry).where(MemoryEntry.workspace_id == workspace.id, MemoryEntry.deleted.is_(False),
        MemoryEntry.status == "confirmed", or_(MemoryEntry.project_id == project_id,
        (MemoryEntry.layer == "personal") & (MemoryEntry.user_id == workspace.owner_user_id)))
    if context_space_id is not None:
        space = await require_owned_space(session, context_space_id)
        if space.project_id != project_id:
            raise AppError("CONTEXT_UNAVAILABLE", "主题不属于当前项目。", 409)
        query = query.where(MemoryEntry.context_space_id == context_space_id)
    rows = list(await session.scalars(query.order_by(MemoryEntry.created_at.desc())))
    return [await memory_value(session, row, data_dir=request.app.state.settings.data_dir) for row in rows]


@router.post("/memory-candidates/{candidate_id}/decision")
async def decide_candidate(candidate_id: str, payload: Decision, session: SessionDep, request: Request):
    async with MemoryLease(session.bind), write_transaction(session):
        row = await require_entity(session, MemoryCandidate, candidate_id)
        await require_owned_project(session, row.project_id, active=True)
        workspace = await get_default_workspace(session)
        operation = "decision"
        previous, signature = await _receipt(session, workspace, operation, payload.request_id, candidate_id,
                                             payload.model_dump(exclude={"request_id"}))
        data_dir = request.app.state.settings.data_dir
        if previous:
            return await _candidate_value(session, row, data_dir=data_dir)
        _revision(row, payload.expected_revision)
        if row.status != "pending":
            raise AppError("DECISION_CONFLICT", "该候选已处理。", 409)
        if payload.decision == "confirm":
            await _scope(session, row.project_id, row)
            await validate_memory_sources(session, row, data_dir=data_dir)
            await _confirm(session, row, workspace, operation, payload.request_id)
        else:
            row.status = "rejected"
            row.revision += 1
            append_event(session, row, workspace=workspace, operation=operation, request_id=payload.request_id,
                         action="reject", from_revision=payload.expected_revision)
        _record(session, workspace, operation, payload.request_id, signature, row)
        return await _candidate_value(session, row, data_dir=data_dir)


@router.post("/sessions/{session_id}/memory-confirmations", status_code=201)
async def confirm_message_memory(session_id: str, payload: MemoryConfirmation, session: SessionDep, request: Request):
    async with MemoryLease(session.bind), write_transaction(session):
        theme = await require_entity(session, Session, session_id)
        await require_owned_project(session, theme.project_id)
        workspace = await get_default_workspace(session)
        operation = "light_confirm"
        previous, signature = await _receipt(session, workspace, operation, payload.request_id, session_id,
                                             payload.model_dump(exclude={"request_id"}))
        data_dir = request.app.state.settings.data_dir
        if previous:
            entry, _ = await _owned_entry(session, previous.result_refs["id"])
            return await memory_value(session, entry, data_dir=data_dir)
        await lock_project(session, theme.project_id)
        await session.refresh(theme)
        space = await require_owned_space(session, theme.space_id, active=True)
        if space.project_id != theme.project_id:
            raise AppError("CONTEXT_UNAVAILABLE", "讨论空间不属于当前项目。", 409)
        await require_content_access(session, "session", theme, action="reference")
        if theme.revision != payload.expected_session_revision:
            raise AppError("VERSION_CONFLICT", "讨论版本已变化，请重新读取后确认。", 409)
        content = _content(payload.content)
        sources = await build_message_source(session, theme, payload.source_message_id, content, data_dir=data_dir)
        personal = payload.scope == "personal"
        candidate = MemoryCandidate(project_id=theme.project_id, workspace_id=workspace.id,
            user_id=workspace.owner_user_id if personal else None, layer="personal" if personal else "project",
            context_space_id=None if personal else theme.space_id, content=content,
            source="message" if sources else "user", source_refs=sources)
        session.add(candidate)
        await session.flush()
        append_event(session, candidate, workspace=workspace, operation=operation, request_id=payload.request_id, action="create")
        entry = await _confirm(session, candidate, workspace, operation, payload.request_id)
        _record(session, workspace, operation, payload.request_id, signature, entry)
        return serialize(entry)


@router.patch("/memory/{memory_id}")
async def patch_memory(memory_id: str, payload: MemoryPatch, session: SessionDep, request: Request):
    async with MemoryLease(session.bind), write_transaction(session):
        entry, workspace = await _owned_entry(session, memory_id, active=True)
        operation = "modify"
        previous, signature = await _receipt(session, workspace, operation, payload.request_id, memory_id,
                                             payload.model_dump(exclude={"request_id"}))
        data_dir = request.app.state.settings.data_dir
        if previous:
            return await memory_value(session, entry, data_dir=data_dir)
        _revision(entry, payload.expected_revision)
        if entry.deleted or entry.status != "confirmed":
            raise AppError("MEMORY_REVOKED", "此记忆已失效。", 409)
        await validate_memory_sources(session, entry, data_dir=data_dir)
        content = _content(payload.content)
        if content != entry.content:
            entry.history = [*entry.history, {"content": entry.content, "changed_at": utcnow()}]
            entry.content = content
            entry.content_sha256 = content_hash(content)
            entry.revision += 1
            entry.index_dirty = True
            entry.index_generation += 1
            append_event(session, entry, workspace=workspace, operation=operation, request_id=payload.request_id,
                         action="modify", from_revision=payload.expected_revision)
        _record(session, workspace, operation, payload.request_id, signature, entry)
        return serialize(entry)


@router.delete("/memory/{memory_id}", status_code=204)
async def delete_memory(memory_id: str, session: SessionDep, expected_revision: Annotated[int, Query(ge=1)],
                        request_id: Annotated[str, Query(min_length=1, max_length=100)]):
    async with MemoryLease(session.bind), write_transaction(session):
        entry, workspace = await _owned_entry(session, memory_id, active=True)
        operation = "revoke"
        previous, signature = await _receipt(session, workspace, operation, request_id, memory_id,
                                             {"expected_revision": expected_revision})
        if not previous:
            _revision(entry, expected_revision)
            if entry.deleted:
                raise AppError("MEMORY_REVOKED", "此记忆已撤销。", 409)
            old_hash = content_hash(entry.content)
            entry.revision += 1
            entry.index_dirty = True
            entry.index_generation += 1
            entry.deleted, entry.status = True, "revoked"
            entry.revoked_at, entry.revoked_reason = utcnow(), "user_revoked"
            append_event(session, entry, workspace=workspace, operation=operation, request_id=request_id,
                         action="revoke", from_revision=expected_revision, reason=entry.revoked_reason, previous_hash=old_hash)
            entry.content, entry.history, entry.origin = "", [], {}
            entry.content_sha256 = content_hash("")
            candidate = await session.get(MemoryCandidate, entry.candidate_id)
            if candidate and candidate.memory_entry_id == entry.id:
                candidate.content, candidate.source, candidate.origin = "", "revoked", {}
            _record(session, workspace, operation, request_id, signature, entry)
    return Response(status_code=204)


@router.get("/memory/{memory_id}/audit")
async def get_memory_audit(memory_id: str, session: SessionDep,
                           limit: Annotated[int, Query(ge=1, le=100)] = 30,
                           cursor: Annotated[str | None, Query(max_length=512)] = None):
    entry, _ = await _owned_entry(session, memory_id)
    return await audit_page(session, entry, limit=limit, cursor=cursor)
