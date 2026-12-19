"""Lifecycle transition rules shared by Project and Space endpoints."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from src.errors import AppError
from src.lifecycle.graph import build_impact
from src.projects.service import lock_project

ALLOWED_TRANSITIONS = {
    "active": {"archived"},
    "archived": {"active", "deleted_pending"},
    "deleted_pending": {"archived", "deleted"},
    "deleted": set(),
}


def _state(entity: Any) -> str:
    return getattr(entity, "lifecycle_state", "active")


async def transition(
    session: AsyncSession,
    *,
    entity: Any,
    kind: str,
    operation_id: str,
    target: str,
    expected_revision: int,
    dependency_digest: str,
    data_dir,
):
    await lock_project(session, entity.id if kind == "project" else entity.project_id)
    await session.refresh(entity)
    current = _state(entity)
    revision = getattr(entity, "lifecycle_revision", 1)
    if target not in {"active", "archived", "deleted_pending", "deleted"}:
        raise AppError("INPUT_INVALID", "Unsupported lifecycle state.", 422)
    if revision != expected_revision:
        raise AppError("VERSION_CONFLICT", "Lifecycle state changed in another view.", 409)
    if target == current:
        return entity
    if target not in ALLOWED_TRANSITIONS[current]:
        raise AppError("LIFECYCLE_TRANSITION_INVALID", f"Cannot move lifecycle from {current} to {target}.", 409)

    impact = await build_impact(session, root_kind=kind, root_id=operation_id,
                                operation={"deleted_pending": "request_delete", "deleted": "finalize_delete"}.get(target, "archive"),
                                data_dir=data_dir)
    if impact["dependency_digest"] != dependency_digest:
        raise AppError("PREVIEW_STALE", "Lifecycle preview is stale; refresh dependencies before confirming.", 409)
    blockers = impact["blockers"]
    if blockers:
        raise AppError("LIFECYCLE_BUSY", "Lifecycle transition is blocked by active or unresolved dependencies.", 409)

    entity.lifecycle_state = target
    entity.lifecycle_revision = revision + 1
    await session.commit()
    return entity
