from typing import Literal

from fastapi import APIRouter
from pydantic import Field, model_validator
from sqlalchemy import func, select

from src.dependencies import SessionDep
from src.errors import AppError
from src.memory.router import Decision
from src.models import Exercise, ExerciseAttempt, LearningState, Project, RoadmapVersion
from src.projects.service import InputModel, Text, Title, lock_project, require_entity
from src.serialization import serialize

router = APIRouter(tags=["learning"])


class RoadmapNode(InputModel):
    id: str = Field(min_length=1, max_length=200)
    title: Title
    description: str = Field(default="", max_length=10_000)


class RoadmapCreate(InputModel):
    title: Title
    nodes: list[RoadmapNode] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique_nodes(self):
        if len({node.id for node in self.nodes}) != len(self.nodes):
            raise ValueError("Roadmap node IDs must be unique")
        return self


class GoalInput(InputModel):
    goal: Text


class LearningStateInput(InputModel):
    node_id: str = Field(min_length=1, max_length=200)
    status: Literal["not_started", "in_progress", "mastered", "needs_review", "completed"]
    notes: str = Field(default="", max_length=100_000)


class ExerciseCreate(InputModel):
    title: Title
    instructions: Text
    starter_code: str = Field(default="", max_length=100_000)
    solution: Text
    test_code: Text
    node_id: str | None = Field(default=None, min_length=1, max_length=200)


class AttemptCreate(InputModel):
    code: Text


class HintInput(AttemptCreate):
    level: int = Field(default=1, ge=1, le=3)


async def require_node(session, project_id: str, node_id: str):
    roadmaps = await session.scalars(
        select(RoadmapVersion).where(
            RoadmapVersion.project_id == project_id,
            RoadmapVersion.status != "rejected",
        )
    )
    if not any(any(node.get("id") == node_id for node in roadmap.nodes) for roadmap in roadmaps):
        raise AppError("NODE_NOT_FOUND", "Learning node does not belong to this project's roadmaps", 404)


@router.get("/projects/{project_id}/roadmaps", summary="List roadmap versions")
async def list_roadmaps(project_id: str, session: SessionDep) -> list[dict]:
    await require_entity(session, Project, project_id)
    rows = await session.scalars(
        select(RoadmapVersion).where(RoadmapVersion.project_id == project_id).order_by(RoadmapVersion.version)
    )
    return [serialize(item) for item in rows]


@router.post("/projects/{project_id}/roadmaps", status_code=201, summary="Create a manual roadmap version")
async def create_roadmap(project_id: str, payload: RoadmapCreate, session: SessionDep) -> dict:
    await lock_project(session, project_id)
    latest = await session.scalar(
        select(func.max(RoadmapVersion.version)).where(RoadmapVersion.project_id == project_id)
    )
    roadmap = RoadmapVersion(
        project_id=project_id,
        title=payload.title,
        nodes=[node.model_dump() for node in payload.nodes],
        version=(latest or 0) + 1,
        source="manual",
    )
    session.add(roadmap)
    await session.commit()
    return serialize(roadmap)


@router.post("/projects/{project_id}/roadmaps/generate", status_code=201, summary="Queue roadmap generation")
async def generate_roadmap(project_id: str, payload: GoalInput, session: SessionDep) -> dict:
    from src.runtime.queue import create_run

    await require_entity(session, Project, project_id)
    run = await create_run(session, project_id, "roadmap", payload.model_dump())
    await session.commit()
    return serialize(run)


@router.post("/roadmaps/{roadmap_id}/decision", summary="Confirm or reject a roadmap version")
async def decide_roadmap(roadmap_id: str, payload: Decision, session: SessionDep) -> dict:
    roadmap = await require_entity(session, RoadmapVersion, roadmap_id)
    project = await lock_project(session, roadmap.project_id)
    await session.refresh(roadmap)
    desired = "confirmed" if payload.decision == "confirm" else "rejected"
    if roadmap.status == "draft":
        roadmap.status = desired
        if desired == "confirmed":
            project.active_roadmap_id = roadmap.id
    elif roadmap.status != desired:
        raise AppError("DECISION_CONFLICT", "This roadmap already has a different decision", 409)
    await session.commit()
    return serialize(roadmap)


@router.post("/projects/{project_id}/learning-states", summary="Save progress on a roadmap node")
async def save_learning_state(project_id: str, payload: LearningStateInput, session: SessionDep) -> dict:
    await lock_project(session, project_id)
    await require_node(session, project_id, payload.node_id)
    state = await session.scalar(
        select(LearningState).where(
            LearningState.project_id == project_id,
            LearningState.node_id == payload.node_id,
        )
    )
    if state is None:
        state = LearningState(project_id=project_id, **payload.model_dump())
        session.add(state)
    else:
        state.status = payload.status
        state.notes = payload.notes
    await session.commit()
    return serialize(state)


@router.post("/projects/{project_id}/exercises", status_code=201, summary="Create a manual exercise")
async def create_exercise(project_id: str, payload: ExerciseCreate, session: SessionDep) -> dict:
    await require_entity(session, Project, project_id)
    if payload.node_id:
        await require_node(session, project_id, payload.node_id)
    exercise = Exercise(project_id=project_id, **payload.model_dump())
    session.add(exercise)
    await session.commit()
    return serialize(exercise, exclude=("solution",))


@router.get("/exercises/{exercise_id}/solution", summary="Reveal an exercise solution")
async def reveal_solution(exercise_id: str, session: SessionDep) -> dict:
    exercise = await require_entity(session, Exercise, exercise_id)
    return {"solution": exercise.solution}


@router.get("/exercises/{exercise_id}/attempts", summary="List exercise attempts")
async def list_attempts(exercise_id: str, session: SessionDep) -> list[dict]:
    await require_entity(session, Exercise, exercise_id)
    attempts = await session.scalars(
        select(ExerciseAttempt)
        .where(ExerciseAttempt.exercise_id == exercise_id)
        .order_by(ExerciseAttempt.created_at)
    )
    return [serialize(item) for item in attempts]


@router.post(
    "/exercises/{exercise_id}/attempts", status_code=201, summary="Submit code for native verification"
)
async def create_attempt(exercise_id: str, payload: AttemptCreate, session: SessionDep) -> dict:
    from src.runtime.queue import create_run

    exercise = await require_entity(session, Exercise, exercise_id)
    attempt = ExerciseAttempt(exercise_id=exercise_id, code=payload.code)
    session.add(attempt)
    await session.flush()
    run = await create_run(
        session, exercise.project_id, "exercise", {"attempt_id": attempt.id, "exercise_id": exercise_id}
    )
    attempt.run_id = run.id
    await session.commit()
    return {"attempt": serialize(attempt), "run": serialize(run)}


@router.post("/exercises/{exercise_id}/hint", status_code=201, summary="Queue a progressive hint")
async def hint(exercise_id: str, payload: HintInput, session: SessionDep) -> dict:
    from src.runtime.queue import create_run

    exercise = await require_entity(session, Exercise, exercise_id)
    run = await create_run(
        session, exercise.project_id, "hint", {"exercise_id": exercise_id, **payload.model_dump()}
    )
    await session.commit()
    return serialize(run)
