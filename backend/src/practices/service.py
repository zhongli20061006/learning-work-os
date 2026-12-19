"""Practice access and immutable, memory-free AI review contexts."""

from copy import deepcopy

from sqlalchemy import select

from src.content_sharing import require_owned_project, require_owned_space
from src.errors import AppError
from src.lifecycle.access import require_content_access, require_run_access
from src.models import ContextSnapshot, ExecutionRun, Practice, Session
from src.projects.service import require_entity


async def require_practice(session, practice_id, *, active=False):
    practice = await require_entity(session, Practice, practice_id)
    await require_owned_project(session, practice.project_id, active=active)
    space = await require_owned_space(session, practice.space_id, active=active)
    if space.project_id != practice.project_id:
        raise AppError("CONTEXT_UNAVAILABLE", "Practice Space is unavailable.", 404)
    await require_content_access(session, "practice", practice, action="reference" if active else "read")
    return practice


async def require_attempt_access(session, attempt, practice, *, action="read"):
    if attempt.practice_id != practice.id:
        raise AppError("CONTEXT_UNAVAILABLE", "Practice evidence is unavailable.", 404)
    if attempt.session_id:
        theme = await session.get(Session, attempt.session_id)
        if not theme or theme.project_id != practice.project_id or theme.space_id != practice.space_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Attempt Session is unavailable.", 404)
        await require_content_access(session, "session", theme, action=action)
    if attempt.run_id:
        run = await session.get(ExecutionRun, attempt.run_id)
        if (not run or run.project_id != practice.project_id
                or run.input_data.get("attempt_id") != attempt.id
                or run.input_data.get("practice_id") != practice.id
                or run.context_snapshot_id != attempt.context_snapshot_id):
            raise AppError("CONTEXT_UNAVAILABLE", "Attempt Run is unavailable.", 404)
        await require_run_access(session, run, action=action)
    if attempt.context_snapshot_id:
        snapshot = await session.get(ContextSnapshot, attempt.context_snapshot_id)
        if (not snapshot or snapshot.project_id != practice.project_id or snapshot.space_id != practice.space_id
                or snapshot.focus.get("kind") != "practice" or snapshot.focus.get("practice_id") != practice.id):
            raise AppError("CONTEXT_UNAVAILABLE", "Attempt frozen context is unavailable.", 404)


async def existing_request(session, project_id, kind, request_id, request):
    run = await session.scalar(select(ExecutionRun).where(
        ExecutionRun.project_id == project_id, ExecutionRun.kind == kind,
        ExecutionRun.input_data["request_id"].as_string() == request_id,
    ))
    if run and run.input_data.get("request") != request:
        raise AppError("IDEMPOTENCY_CONFLICT", "Request identifier was already used for different input.", 409)
    return run


async def freeze_review_context(session, practice, session_id=None):
    """Copy only the original source target; never resolve the current node or memory."""
    resolved = {}
    source = await session.get(ExecutionRun, practice.source_run_id) if practice.source_run_id else None
    snapshot = await session.get(ContextSnapshot, source.context_snapshot_id) if source and source.context_snapshot_id else None
    if source:
        if source.project_id != practice.project_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Practice source belongs to a different Project.", 404)
        await require_run_access(session, source, action="reference")
    if snapshot:
        if snapshot.project_id != practice.project_id or snapshot.space_id != practice.space_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Practice source context is unavailable.", 404)
        original = snapshot.resolved_context or {}
        if original.get("node") and (
            original["node"].get("node_id") != practice.node_id
            or original["node"].get("node_revision_id") != practice.node_revision_id
        ):
            raise AppError("CONTEXT_UNAVAILABLE", "Practice target differs from its frozen source.", 409)
        resolved = {key: deepcopy(original[key]) for key in (
            "project", "space", "node", "graph", "material", "source_references") if key in original}
    elif source and source.kind == "node_practice_generate":
        raise AppError("CONTEXT_UNAVAILABLE", "The original Practice target is unavailable.", 409)
    # Material/manual legacy questions without a node snapshot are reviewed solely
    # against their saved instructions. No replacement/current node is guessed.
    resolved["practice"] = {"id": practice.id, "type": practice.type, "title": practice.title,
                            "instructions": practice.instructions}
    from src.agents.dependencies import run_material_ids

    resolved["memory_refs"] = []
    resolved["confirmed_memory"] = []
    resolved["source_dependencies"] = {"version": 1, "material_ids": sorted(
        await run_material_ids(session, source, snapshot) if source else []), "memory_refs": [], "snapshot_ids": []}
    frozen = ContextSnapshot(project_id=practice.project_id, space_id=practice.space_id,
        session_id=session_id, scope="session" if session_id else "space",
        focus={"kind": "practice", "practice_id": practice.id, "space_id": practice.space_id},
        resolved_context=resolved, evidence_refs=[], source="practice_review")
    session.add(frozen)
    await session.flush()
    return frozen
