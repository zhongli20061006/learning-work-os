"""Read-only lifecycle ledger reconciliation for isolated recovery drills."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Artifact, Assessment, ContentLifecycle, Material, Session

CONTENT_MODELS = {
    "material": Material,
    "session": Session,
    "evidence": Assessment,
    "artifact": Artifact,
}


async def reconcile_lifecycle(session: AsyncSession) -> dict:
    issues = []
    rows = list(await session.scalars(select(ContentLifecycle).order_by(ContentLifecycle.kind, ContentLifecycle.content_id)))
    for row in rows:
        model = CONTENT_MODELS.get(row.kind)
        entity = await session.get(model, row.content_id) if model else None
        if entity is None:
            issues.append({"code": "ORPHAN_CONTENT_LIFECYCLE", "kind": row.kind, "content_id": row.content_id})
        if len(row.dependency_digest) != 64:
            issues.append({"code": "INVALID_DEPENDENCY_DIGEST", "kind": row.kind, "content_id": row.content_id})
    return {"ok": not issues, "issues": issues, "rows": len(rows)}
