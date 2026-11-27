"""Explicit read-only lookup and one coordinated activity action endpoint."""

import json

from fastapi import APIRouter, Query, Request
from pydantic import TypeAdapter, ValidationError

from src.dependencies import SessionDep
from src.errors import AppError
from src.learning.activities import choose_activity_session, get_current_activity
from src.learning.activity_contracts import ActivitySessionInput, ActivityTarget
from src.learning.activity_transfer import router as activity_transfer_router
from src.learning.resume_contracts import ResumePut

router = APIRouter(tags=["learning activities"])
router.include_router(activity_transfer_router)


@router.get("/spaces/{space_id}/learning-resume")
async def read_resume(space_id: str, session: SessionDep, request: Request):
    from src.learning.resume import get_resume

    return await get_resume(session, space_id, data_dir=request.app.state.settings.data_dir)


@router.put("/spaces/{space_id}/learning-resume")
async def write_resume(space_id: str, payload: ResumePut,
                       session: SessionDep, request: Request):
    from src.learning.resume import put_resume

    return await put_resume(session, space_id, payload, data_dir=request.app.state.settings.data_dir)


@router.get("/spaces/{space_id}/learning-activities/current")
async def get_activity(space_id: str, session: SessionDep, target: str = Query(max_length=4000)):
    try:
        parsed = TypeAdapter(ActivityTarget).validate_python(json.loads(target))
    except (ValueError, ValidationError) as exc:
        raise AppError("INPUT_INVALID", "Target must be a valid structured activity target.", 422) from exc
    return await get_current_activity(session, space_id, parsed)


@router.post("/spaces/{space_id}/learning-activities/sessions")
async def choose_session(space_id: str, payload: ActivitySessionInput, session: SessionDep, request: Request):
    return await choose_activity_session(session, space_id, payload, data_dir=request.app.state.settings.data_dir)
