from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query

from src.dependencies import SessionDep
from src.history.service import query_history

router = APIRouter(tags=["history"])

HistoryType = Literal["all", "learning", "work", "session", "task", "run", "artifact"]
HistorySort = Literal["created_at_desc", "created_at_asc", "updated_at_desc", "updated_at_asc"]


@router.get("/history")
async def list_history(
    session: SessionDep,
    type: HistoryType = Query(default="all"),
    q: str = Query(default="", max_length=200),
    sort: HistorySort = Query(default="created_at_desc"),
    cursor: str | None = Query(default=None, max_length=2048),
    limit: int = Query(default=30, ge=1, le=100),
    project_id: UUID | None = Query(default=None),
    space_id: UUID | None = Query(default=None),
    activity_id: UUID | None = Query(default=None),
    activity_kind: Literal["node", "practice", "material", "exploration"] | None = Query(default=None),
):
    return await query_history(session, type_filter=type, query=q.strip(), sort=sort,
                               cursor=cursor, limit=limit,
                               project_id=str(project_id) if project_id else None,
                               space_id=str(space_id) if space_id else None,
                               activity_id=str(activity_id) if activity_id else None,
                               activity_kind=activity_kind)
