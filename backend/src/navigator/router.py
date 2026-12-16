from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import select

from src.agents.context import freeze_context
from src.agents.registry import resolve_agent
from src.content_sharing import require_owned_project
from src.database import write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.lifecycle.access import content_state
from src.models import Assessment, ExecutionRun, LearningGraph, Space
from src.projects.service import InputModel, lock_project
from src.runtime.queue import create_run
from src.serialization import serialize

router = APIRouter(tags=["navigator"])


class NavigatorRequest(InputModel):
    space_id: str | None = None
    assessment_ids: list[str] = Field(default_factory=list, max_length=50)
    request_id: str = Field(min_length=1, max_length=100)


@router.post("/projects/{project_id}/navigator", status_code=201)
async def request_recommendations(project_id: str, payload: NavigatorRequest, session: SessionDep):
    async with write_transaction(session):
        return await _request_recommendations(project_id, payload, session)


async def _request_recommendations(project_id: str, payload: NavigatorRequest, session: SessionDep):
    await require_owned_project(session, project_id, active=True)
    space = await session.get(Space, payload.space_id) if payload.space_id else None
    if payload.space_id and (not space or space.project_id != project_id or space.status != "active"):
        raise AppError("CONTEXT_UNAVAILABLE", "Navigator Space is unavailable.", 404)
    await lock_project(session, project_id)
    existing = await session.scalar(select(ExecutionRun).where(
        ExecutionRun.project_id == project_id, ExecutionRun.kind == "navigator",
        ExecutionRun.input_data["request_id"].as_string() == payload.request_id))
    if existing:
        return serialize(existing)
    snapshot = await freeze_context(session, project_id, space.id if space else None,
        assessment_ids=payload.assessment_ids, source="navigator_request")
    agent = await resolve_agent(session, "navigator")
    run = await create_run(session, project_id, "navigator", {
        "space_id": space.id if space else None, "assessment_ids": list(dict.fromkeys(payload.assessment_ids)),
        "request_id": payload.request_id,
    }, context_snapshot_id=snapshot.id, agent_definition_id=agent.id)
    await session.commit()
    return serialize(run)


@router.get("/projects/{project_id}/navigator")
async def latest_recommendations(project_id: str, session: SessionDep):
    await require_owned_project(session, project_id)
    run = await session.scalar(select(ExecutionRun).where(
        ExecutionRun.project_id == project_id, ExecutionRun.kind == "navigator",
        ExecutionRun.status == "succeeded").order_by(ExecutionRun.updated_at.desc()))
    if not run:
        return {"run": None, "recommendations": [], "is_stale": False}
    fingerprint = (run.result or {}).get("fingerprint", {})
    stale = False
    for entry in fingerprint.get("active_graph_versions", []):
        graph = await session.scalar(select(LearningGraph).where(LearningGraph.space_id == entry.get("space_id")))
        if (graph.active_version_id if graph else None) != entry.get("version_id"):
            stale = True
    for assessment_id in run.input_data.get("assessment_ids", []):
        assessment = await session.get(Assessment, assessment_id)
        if not assessment or not assessment.confirmed_by_user or await content_state(session, "evidence", assessment_id) != "active":
            stale = True
            break
    return {"run": serialize(run), "recommendations": (run.result or {}).get("recommendations", []),
            "fingerprint": fingerprint, "is_stale": stale}
