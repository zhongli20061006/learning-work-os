from fastapi import APIRouter
from pydantic import Field, StrictBool
from sqlalchemy import select

from src.agents.context import freeze_context
from src.agents.registry import resolve_agent
from src.content_sharing import require_owned_project, require_owned_space
from src.dependencies import SessionDep
from src.errors import AppError
from src.lifecycle.access import require_content_access
from src.models import (
    GraphVersionNode,
    LearningGraph,
    LearningGraphVersion,
    LearningNode,
    LearningNodeRevision,
    Material,
    Practice,
    PracticeAttempt,
    PracticeCodingConfig,
    Session,
    Space,
)
from src.practices.serialization import serialize_public_practice
from src.projects.service import InputModel, Text, Title, require_entity
from src.runtime.queue import create_run
from src.serialization import serialize

router = APIRouter(tags=["practices"])


async def require_active_version_node(session, space: Space, node_id: str, node_revision_id: str) -> LearningNode:
    """A practice may only bind a node revision that is a member of this Space's
    current confirmed graph version. Shared by manual and generated practices."""
    node = await require_entity(session, LearningNode, node_id)
    revision = await session.get(LearningNodeRevision, node_revision_id)
    graph = await session.get(LearningGraph, node.graph_id)
    member = await session.scalar(select(GraphVersionNode.id).join(
        LearningGraphVersion, GraphVersionNode.graph_version_id == LearningGraphVersion.id).where(
            GraphVersionNode.node_id == node.id, GraphVersionNode.node_revision_id == node_revision_id,
            LearningGraphVersion.id == graph.active_version_id)) if graph and graph.active_version_id else None
    if (node.project_id != space.project_id or graph.space_id != space.id or not revision
            or revision.node_id != node.id or not member):
        raise AppError("CONTEXT_UNAVAILABLE", "Practice node must belong to the active graph version.", 422)
    return node


class CodingConfigInput(InputModel):
    language: str = "python"
    starter_code: str = Field(default="", max_length=100_000)
    solution: str = Field(default="", max_length=100_000)
    test_code: str = Field(default="", max_length=100_000)


class PracticeCreate(InputModel):
    type: str = "coding"
    title: Title
    instructions: Text
    node_id: str | None = None
    node_revision_id: str | None = None
    difficulty: int | None = Field(default=None, ge=1, le=5)
    coding_config: CodingConfigInput


class AttemptCreate(InputModel):
    submission: dict
    session_id: str | None = None
    network_enabled: StrictBool = False


class HintInput(InputModel):
    code: str = Field(default="", max_length=100_000)
    level: int = Field(ge=1, le=3)
    session_id: str | None = None


@router.post("/spaces/{space_id}/practices", status_code=201)
async def create_practice(space_id: str, payload: PracticeCreate, session: SessionDep):
    space = await require_owned_space(session, space_id, active=True)
    if space.status != "active" or "learning" not in space.capabilities:
        raise AppError("SPACE_CAPABILITY_DISABLED", "Learning must be enabled in an active Space.", 409)
    if payload.type != "coding":
        raise AppError("PRACTICE_UNSUPPORTED", "This release supports Python coding practice only.", 422)
    config = payload.coding_config
    if config.language != "python":
        raise AppError("PRACTICE_UNSUPPORTED", "This release supports Python coding practice only.", 422)
    if bool(payload.node_id) != bool(payload.node_revision_id):
        raise AppError("INPUT_INVALID", "A linked practice must specify both node and node revision.", 422)
    if payload.node_id:
        await require_active_version_node(session, space, payload.node_id, payload.node_revision_id)
    practice = Practice(project_id=space.project_id, space_id=space.id, node_id=payload.node_id,
                        node_revision_id=payload.node_revision_id, title=payload.title,
                        instructions=payload.instructions, type="coding", difficulty=payload.difficulty,
                        source="manual")
    session.add(practice)
    await session.flush()
    session.add(PracticeCodingConfig(practice_id=practice.id, language="python", runner="python-unittest",
        starter_code=config.starter_code, solution=config.solution, test_code=config.test_code))
    await session.commit()
    return await serialize_public_practice(session, practice)


@router.get("/practices/{practice_id}")
async def get_practice(practice_id: str, session: SessionDep):
    practice = await require_entity(session, Practice, practice_id)
    await require_owned_project(session, practice.project_id)
    return await serialize_public_practice(session, practice)


@router.get("/practices/{practice_id}/solution")
async def get_solution(practice_id: str, session: SessionDep):
    practice = await require_entity(session, Practice, practice_id)
    await require_owned_project(session, practice.project_id)
    config = await session.get(PracticeCodingConfig, practice.id)
    if not config:
        raise AppError("NOT_FOUND", "Practice solution is unavailable.", 404)
    return {"solution": config.solution}


@router.get("/practices/{practice_id}/attempts")
async def list_attempts(practice_id: str, session: SessionDep):
    practice = await require_entity(session, Practice, practice_id)
    await require_owned_project(session, practice.project_id)
    rows = await session.scalars(select(PracticeAttempt).where(PracticeAttempt.practice_id == practice_id)
                                 .order_by(PracticeAttempt.created_at))
    return [serialize(row) for row in rows]


@router.post("/practices/{practice_id}/attempts", status_code=201)
async def create_attempt(practice_id: str, payload: AttemptCreate, session: SessionDep):
    practice = await require_entity(session, Practice, practice_id)
    await require_owned_project(session, practice.project_id, active=True)
    if payload.submission.get("language") != "python" or not isinstance(payload.submission.get("code"), str):
        raise AppError("INPUT_INVALID", "Submission must contain Python source code.", 422)
    theme = await session.get(Session, payload.session_id) if payload.session_id else None
    if payload.session_id and (not theme or theme.project_id != practice.project_id or theme.space_id != practice.space_id):
        raise AppError("CONTEXT_UNAVAILABLE", "Session is not bound to this Practice Space.", 404)
    focus = {"kind": "practice", "practice_id": practice.id}
    snapshot = await freeze_context(session, practice.project_id, practice.space_id,
                                    theme.id if theme else None, focus)
    attempt = PracticeAttempt(practice_id=practice.id, session_id=theme.id if theme else None,
        context_snapshot_id=snapshot.id, submission=payload.submission, status="queued")
    session.add(attempt)
    await session.flush()
    run = await create_run(session, practice.project_id, "exercise", {
        "practice_id": practice.id, "attempt_id": attempt.id, "network_enabled": payload.network_enabled,
    }, session_id=theme.id if theme else None, context_snapshot_id=snapshot.id)
    attempt.run_id = run.id
    await session.commit()
    return {"attempt": serialize(attempt), "run": serialize(run)}


@router.post("/practices/{practice_id}/hint", status_code=201)
async def hint(practice_id: str, payload: HintInput, session: SessionDep):
    practice = await require_entity(session, Practice, practice_id)
    await require_owned_project(session, practice.project_id, active=True)
    theme = await session.get(Session, payload.session_id) if payload.session_id else None
    if payload.session_id and (not theme or theme.project_id != practice.project_id or theme.space_id != practice.space_id):
        raise AppError("CONTEXT_UNAVAILABLE", "Session is not bound to this Practice Space.", 404)
    snapshot = await freeze_context(session, practice.project_id, practice.space_id,
                                    theme.id if theme else None, {"kind": "practice", "practice_id": practice.id})
    agent = await resolve_agent(session, "tutor")
    run = await create_run(session, practice.project_id, "hint", {
        "practice_id": practice.id, "code": payload.code, "level": payload.level,
    }, session_id=theme.id if theme else None, context_snapshot_id=snapshot.id, agent_definition_id=agent.id)
    await session.commit()
    return serialize(run)


class GeneratePracticeInput(InputModel):
    space_id: str
    path: str
    goal: str = ""
    node_id: str | None = None
    node_revision_id: str | None = None


@router.post("/materials/{material_id}/practices/generate", status_code=201)
async def generate_practice(material_id: str, body: GeneratePracticeInput, session: SessionDep):
    material = await require_entity(session, Material, material_id)
    await require_owned_project(session, material.project_id, active=True)
    await require_content_access(session, "material", material, action="reference")
    space = await require_owned_space(session, body.space_id, active=True)
    if space.project_id != material.project_id or "learning" not in space.capabilities or "reading" not in space.capabilities:
        raise AppError("CONTEXT_UNAVAILABLE", "Material and learning Space must belong to the same project.", 409)
    if bool(body.node_id) != bool(body.node_revision_id):
        raise AppError("INPUT_INVALID", "A linked practice must specify both node and node revision.", 422)
    focus = {"kind": "material", "material_id": material.id, "path": body.path}
    if body.node_id:
        node = await require_active_version_node(session, space, body.node_id, body.node_revision_id)
        graph = await session.get(LearningGraph, node.graph_id)
        focus = {"kind": "node", "graph_version_id": graph.active_version_id, "node_id": node.id,
                 "node_revision_id": body.node_revision_id}
    snapshot = await freeze_context(session, material.project_id, space.id, focus=focus)
    agent = await resolve_agent(session, "tutor")
    run = await create_run(session, material.project_id, "exercise_generate", {
        "material_id": material.id, "space_id": space.id, "path": body.path, "goal": body.goal,
        "node_id": body.node_id, "node_revision_id": body.node_revision_id,
    }, context_snapshot_id=snapshot.id, agent_definition_id=agent.id)
    await session.commit()
    return serialize(run)
