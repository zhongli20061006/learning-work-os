from typing import Literal

from fastapi import APIRouter, Response
from pydantic import Field
from sqlalchemy import select, update

from src.content_sharing import require_owned_project
from src.dependencies import SessionDep
from src.errors import AppError
from src.identity.service import ensure_identity
from src.memory import service
from src.models import LearningNode, MemoryCandidate, MemoryEntry, Session, utcnow
from src.projects.service import InputModel, Text, require_entity
from src.serialization import serialize

router = APIRouter(tags=["memory"])


class CandidateCreate(InputModel):
    layer: Literal["personal", "project", "session", "learning"]
    content: Text
    source: str = Field(default="user", max_length=10_000)
    session_id: str | None = None
    node_id: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)


class Decision(InputModel):
    decision: Literal["confirm", "reject"]


class MemoryPatch(InputModel):
    content: Text


@router.post("/projects/{project_id}/memory-candidates", status_code=201, summary="Create a memory candidate")
async def create_candidate(project_id: str, payload: CandidateCreate, session: SessionDep) -> dict:
    await require_owned_project(session, project_id, active=True)
    if not payload.content.strip():
        raise AppError("INVALID_INPUT", "Memory content cannot be blank")
    user, workspace = await ensure_identity(session)
    theme = await session.get(Session, payload.session_id) if payload.session_id else None
    node = await session.get(LearningNode, payload.node_id) if payload.node_id else None
    if payload.layer == "session" and (not theme or theme.project_id != project_id):
        raise AppError("CONTEXT_UNAVAILABLE", "Session memory must reference a Session in this project.", 404)
    if payload.layer == "learning" and (not node or node.project_id != project_id):
        raise AppError("CONTEXT_UNAVAILABLE", "Learning memory must reference a node in this project.", 404)
    if payload.layer not in {"session", "learning"} and (payload.session_id or payload.node_id):
        raise AppError("INPUT_INVALID", "This memory layer cannot use Session or node scope.", 422)
    candidate = MemoryCandidate(project_id=project_id, user_id=user.id if payload.layer == "personal" else None,
        workspace_id=workspace.id, session_id=theme.id if theme else None, node_id=node.id if node else None,
        layer=payload.layer, content=payload.content, source=payload.source, origin={"source": payload.source},
        confidence=payload.confidence, status="pending")
    session.add(candidate)
    await session.commit()
    return serialize(candidate)


@router.get("/projects/{project_id}/memory-candidates")
async def list_candidates(project_id: str, session: SessionDep):
    await require_owned_project(session, project_id)
    rows = await session.scalars(select(MemoryCandidate).where(MemoryCandidate.project_id == project_id)
                                 .order_by(MemoryCandidate.created_at.desc()))
    return [serialize(row) for row in rows]


@router.get("/projects/{project_id}/memory")
async def list_memory(project_id: str, session: SessionDep):
    await require_owned_project(session, project_id)
    user, _workspace = await ensure_identity(session)
    rows = await session.scalars(select(MemoryEntry).where(
        MemoryEntry.deleted.is_(False), MemoryEntry.status == "confirmed",
        ((MemoryEntry.project_id == project_id) | ((MemoryEntry.layer == "personal") & (MemoryEntry.user_id == user.id)))
    ).order_by(MemoryEntry.created_at.desc()))
    return [serialize(row) for row in rows]


@router.post("/memory-candidates/{candidate_id}/decision", summary="Confirm or reject a memory candidate")
async def decide_candidate(candidate_id: str, payload: Decision, session: SessionDep) -> dict:
    candidate = await require_entity(session, MemoryCandidate, candidate_id)
    await require_owned_project(session, candidate.project_id, active=True)
    desired = "confirmed" if payload.decision == "confirm" else "rejected"
    # A conditional write serializes decisions and prevents two confirmed entries.
    await session.execute(
        update(MemoryCandidate)
        .where(MemoryCandidate.id == candidate_id, MemoryCandidate.status == "pending")
        .values(status=desired)
    )
    await session.refresh(candidate)
    if candidate.status != desired:
        raise AppError("DECISION_CONFLICT", "This candidate already has a different decision", 409)
    if desired == "confirmed":
        entry = await session.scalar(select(MemoryEntry).where(MemoryEntry.candidate_id == candidate_id))
        if entry is None:
            user, workspace = await ensure_identity(session)
            personal = candidate.layer == "personal"
            entry = MemoryEntry(
                project_id=None if personal else candidate.project_id,
                user_id=user.id if personal else None,
                workspace_id=workspace.id,
                session_id=candidate.session_id,
                node_id=candidate.node_id,
                layer=candidate.layer,
                content=candidate.content,
                source=candidate.source,
                origin=candidate.origin,
                confidence=candidate.confidence,
                candidate_id=candidate_id,
                history=[],
                deleted=False,
                status="confirmed",
            )
            session.add(entry)
            await session.flush()
        candidate.memory_entry_id = entry.id
    await session.commit()
    return serialize(candidate)


@router.patch("/memory/{memory_id}", summary="Edit confirmed memory with its previous value retained")
async def patch_memory(memory_id: str, payload: MemoryPatch, session: SessionDep) -> dict:
    entry = await require_entity(session, MemoryEntry, memory_id)
    if entry.project_id:
        await require_owned_project(session, entry.project_id, active=True)
    else:
        user, workspace = await ensure_identity(session)
        if entry.user_id != user.id or entry.workspace_id != workspace.id:
            raise AppError("NOT_FOUND", "Memory was not found", 404)
    await service.lock_entry(session, entry)
    if entry.deleted:
        raise AppError("NOT_FOUND", "Memory was deleted", 404)
    if not payload.content.strip():
        raise AppError("INVALID_INPUT", "Memory content cannot be blank")
    if payload.content != entry.content:
        entry.history = [*entry.history, {"content": entry.content, "changed_at": utcnow()}]
        entry.content = payload.content
    await session.commit()
    return serialize(entry)


@router.delete("/memory/{memory_id}", status_code=204, summary="Delete a confirmed memory entry")
async def delete_memory(memory_id: str, session: SessionDep):
    entry = await require_entity(session, MemoryEntry, memory_id)
    if entry.project_id:
        await require_owned_project(session, entry.project_id, active=True)
    else:
        user, workspace = await ensure_identity(session)
        if entry.user_id != user.id or entry.workspace_id != workspace.id:
            raise AppError("NOT_FOUND", "Memory was not found", 404)
    await service.lock_entry(session, entry)
    entry.deleted = True
    entry.status = "expired"
    entry.content = ""
    entry.history = []
    entry.origin = {}
    await session.commit()
    return Response(status_code=204)
