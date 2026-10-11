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


async def confirmed_for_project(session, project_id: str, *, session_id: str | None = None,
                                node_id: str | None = None) -> list[MemoryEntry]:
    """Personal/project memories are shared by scope; narrower layers require an exact focus."""
    query = select(MemoryEntry).where(MemoryEntry.deleted.is_(False), MemoryEntry.status == "confirmed").where(
        or_(MemoryEntry.layer == "personal", MemoryEntry.project_id == project_id)
    )
    if session_id is None:
        query = query.where(MemoryEntry.layer != "session")
    else:
        query = query.where(or_(MemoryEntry.layer != "session", MemoryEntry.session_id == session_id))
    if node_id is None:
        query = query.where(MemoryEntry.layer != "learning")
    else:
        query = query.where(or_(MemoryEntry.layer != "learning", MemoryEntry.node_id == node_id))
    rows = await session.scalars(query.order_by(MemoryEntry.created_at))
    return list(rows)
