from typing import Literal

from fastapi import APIRouter, Response
from pydantic import Field
from sqlalchemy import select, update

from src.dependencies import SessionDep
from src.errors import AppError
from src.memory import service
from src.models import MemoryCandidate, MemoryEntry, Project, utcnow
from src.projects.service import InputModel, Text, require_entity
from src.serialization import serialize

router = APIRouter(tags=["memory"])


class CandidateCreate(InputModel):
    layer: Literal["personal", "project", "conversation", "learning"]
    content: Text
    source: str = Field(default="user", max_length=10_000)


class Decision(InputModel):
    decision: Literal["confirm", "reject"]


class MemoryPatch(InputModel):
    content: Text


@router.post("/projects/{project_id}/memory-candidates", status_code=201, summary="Create a memory candidate")
async def create_candidate(project_id: str, payload: CandidateCreate, session: SessionDep) -> dict:
    await require_entity(session, Project, project_id)
    if not payload.content.strip():
        raise AppError("INVALID_INPUT", "Memory content cannot be blank")
    candidate = MemoryCandidate(project_id=project_id, **payload.model_dump())
    session.add(candidate)
    await session.commit()
    return serialize(candidate)


@router.post("/memory-candidates/{candidate_id}/decision", summary="Confirm or reject a memory candidate")
async def decide_candidate(candidate_id: str, payload: Decision, session: SessionDep) -> dict:
    candidate = await require_entity(session, MemoryCandidate, candidate_id)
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
            entry = MemoryEntry(
                project_id=candidate.project_id,
                layer=candidate.layer,
                content=candidate.content,
                source=candidate.source,
                candidate_id=candidate_id,
                history=[],
            )
            session.add(entry)
            await session.flush()
        candidate.memory_entry_id = entry.id
    await session.commit()
    return serialize(candidate)


@router.patch("/memory/{memory_id}", summary="Edit confirmed memory with its previous value retained")
async def patch_memory(memory_id: str, payload: MemoryPatch, session: SessionDep) -> dict:
    entry = await require_entity(session, MemoryEntry, memory_id)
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
    await service.lock_entry(session, entry)
    entry.deleted = True
    await session.commit()
    return Response(status_code=204)
