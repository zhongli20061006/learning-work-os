from sqlalchemy import or_, select, update

from src.errors import AppError
from src.models import MemoryEntry, utcnow


async def lock_entry(session, entry):
    result = await session.execute(
        update(MemoryEntry).where(MemoryEntry.id == entry.id).values(updated_at=utcnow())
    )
    if result.rowcount != 1:
        raise AppError("NOT_FOUND", "Memory was deleted", 404)
    await session.refresh(entry)


async def confirmed_for_project(session, project_id: str) -> list[MemoryEntry]:
    """Personal memories are shared; other layers retain their project boundary."""
    rows = await session.scalars(
        select(MemoryEntry)
        .where(
            MemoryEntry.deleted.is_(False),
            or_(MemoryEntry.project_id == project_id, MemoryEntry.layer == "personal"),
        )
        .order_by(MemoryEntry.created_at)
    )
    return list(rows)
