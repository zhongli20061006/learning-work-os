from fastapi import APIRouter, Request
from pydantic import Field
from sqlalchemy import select

from src.content_sharing import content_overview, require_owned_project, require_owned_space
from src.database import write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.lifecycle.access import visible_content
from src.lifecycle.graph import build_space_impact
from src.lifecycle.state import transition as transition_lifecycle
from src.models import (
    Artifact,
    LearningGraph,
    LearningGraphAssociation,
    LearningGraphVersion,
    Material,
    Practice,
    Project,
    Proposal,
    Session,
    Space,
    SpaceMaterial,
    Task,
    TaskAssociation,
    manual_task_scope,
)
from src.practices.serialization import serialize_public_practices
from src.projects.service import InputModel, Title, require_entity
from src.serialization import serialize

router = APIRouter(tags=["spaces"])


@router.get("/spaces/{space_id}/lifecycle-impact")
async def space_lifecycle_impact(space_id: str, session: SessionDep, request: Request, operation: str = "request_delete"):
    """Read-only lifecycle dependency preview; no state or file mutation."""
    return await build_space_impact(session, space_id, operation, request.app.state.settings.data_dir)
CAPABILITIES = {"learning", "reading", "work"}


class SpaceCreate(InputModel):
    name: Title
    preset: str = Field(default="custom", max_length=40)
    capabilities: list[str] = Field(default_factory=list, max_length=3)


class SpacePatch(InputModel):
    name: Title | None = None
    preset: str | None = Field(default=None, max_length=40)
    capabilities: list[str] | None = Field(default=None, max_length=3)
    status: str | None = None
    expected_revision: int = Field(ge=1)


class LifecycleChange(InputModel):
    state: str
    expected_lifecycle_revision: int = Field(ge=1)
    dependency_digest: str = Field(min_length=64, max_length=64)


def check_capabilities(values: list[str]):
    if len(values) != len(set(values)) or set(values) - CAPABILITIES:
        raise AppError("INPUT_INVALID", "Capabilities must be a unique subset of learning, reading and work.", 422)


async def initialize_learning_graph(session, space: Space):
    if not await session.scalar(select(LearningGraph.id).where(LearningGraph.space_id == space.id)):
        project = await require_entity(session, Project, space.project_id)
        session.add(LearningGraph(space_id=space.id, workspace_id=project.workspace_id,
                                  title=project.title, goal="", origin="unknown", active_version_id=None))


@router.get("/projects/{project_id}/spaces")
async def list_spaces(project_id: str, session: SessionDep):
    await require_owned_project(session, project_id)
    items = await session.scalars(select(Space).where(Space.project_id == project_id).order_by(Space.created_at))
    return [serialize(item) for item in items]


@router.post("/projects/{project_id}/spaces", status_code=201)
async def create_space(project_id: str, payload: SpaceCreate, session: SessionDep):
    await require_owned_project(session, project_id, active=True)
    check_capabilities(payload.capabilities)
    space = Space(project_id=project_id, name=payload.name, preset=payload.preset, capabilities=payload.capabilities)
    session.add(space)
    await session.flush()
    if "learning" in space.capabilities:
        await initialize_learning_graph(session, space)
    await session.commit()
    return serialize(space)


@router.get("/spaces/{space_id}")
async def get_space(space_id: str, session: SessionDep):
    return serialize(await require_owned_space(session, space_id))


@router.patch("/spaces/{space_id}")
async def patch_space(space_id: str, payload: SpacePatch, session: SessionDep):
    if payload.status is not None:
        from src.memory.service import MemoryLease

        async with MemoryLease(session.bind), write_transaction(session):
            return await _patch_space(space_id, payload, session)
    async with write_transaction(session):
        return await _patch_space(space_id, payload, session)


async def _patch_space(space_id, payload, session):
    space = await require_owned_space(session, space_id, active=True)
    if space.revision != payload.expected_revision:
        raise AppError("VERSION_CONFLICT", "Space changed in another view.", 409)
    fields = payload.model_dump(exclude={"expected_revision"}, exclude_unset=True)
    if "capabilities" in fields and fields["capabilities"] is not None:
        check_capabilities(fields["capabilities"])
        old, new = set(space.capabilities), set(fields["capabilities"])
        removed = old - new
        graph = await session.scalar(select(LearningGraph).where(LearningGraph.space_id == space.id))
        if "learning" in removed and graph:
            versions = await session.scalar(select(LearningGraphVersion.id).where(LearningGraphVersion.graph_id == graph.id).limit(1))
            practices = await session.scalar(select(Practice.id).where(Practice.space_id == space.id).limit(1))
            if versions or practices:
                raise AppError("SPACE_CAPABILITY_IN_USE", "Learning data exists in this Space.", 409)
            await session.delete(graph)
        if "reading" in removed:
            from src.models import LearningNodeMaterial, MaterialDocument

            has_material = await session.scalar(select(SpaceMaterial.id).where(
                SpaceMaterial.space_id == space.id).limit(1))
            has_node_material = await session.scalar(select(LearningNodeMaterial.id).where(
                LearningNodeMaterial.created_in_space_id == space.id).limit(1))
            has_uploaded_material = await session.scalar(
                select(MaterialDocument.material_id).join(
                    SpaceMaterial, SpaceMaterial.material_id == MaterialDocument.material_id,
                ).where(SpaceMaterial.space_id == space.id).limit(1)
            )
            if has_material or has_node_material or has_uploaded_material:
                raise AppError(
                    "SPACE_CAPABILITY_IN_USE",
                    "Materials, uploaded originals or node links remain in this Space.",
                    409,
                )
        if "work" in removed:
            active = await session.scalar(select(Task.id).where(Task.space_id == space.id).limit(1))
            delivery = await session.scalar(select(Proposal.id).where(Proposal.delivery_space_id == space.id).limit(1))
            if active or delivery:
                raise AppError("SPACE_CAPABILITY_IN_USE", "Work tasks or deliveries exist in this Space.", 409)
    if fields.get("status") not in (None, "active", "archived"):
        raise AppError("INPUT_INVALID", "Space status must be active or archived.", 422)
    if fields.get("status") == "archived":
        active = await session.scalar(select(Session.id).where(Session.space_id == space.id, Session.status == "active").limit(1))
        busy = await session.scalar(select(Task.id).where(Task.space_id == space.id, Task.status.in_(["running", "waiting_review"])).limit(1))
        if active or busy:
            raise AppError("SPACE_BUSY", "Pause active Sessions and finish Work before archiving this Space.", 409)
    for key, value in fields.items():
        if value is None:
            raise AppError("INPUT_INVALID", "Space fields cannot be null.", 422)
        setattr(space, key, value)
    space.revision += 1
    if "learning" in space.capabilities:
        await initialize_learning_graph(session, space)
    await session.commit()
    return serialize(space)


@router.post("/spaces/{space_id}/lifecycle")
async def change_space_lifecycle(space_id: str, payload: LifecycleChange, request: Request, session: SessionDep):
    from src.memory.service import MemoryLease

    async with MemoryLease(session.bind), write_transaction(session):
        return await _change_space_lifecycle(space_id, payload, request, session)


async def _change_space_lifecycle(space_id, payload, request, session):
    space = await require_owned_space(session, space_id)
    changed = await transition_lifecycle(
        session,
        entity=space,
        kind="space",
        operation_id=space_id,
        target=payload.state,
        expected_revision=payload.expected_lifecycle_revision,
        dependency_digest=payload.dependency_digest,
        data_dir=request.app.state.settings.data_dir,
    )
    return serialize(changed)


@router.get("/spaces/{space_id}/overview")
async def space_overview(space_id: str, session: SessionDep):
    space = await require_owned_space(session, space_id)
    sessions = list(await session.scalars(select(Session).where(Session.space_id == space_id).order_by(Session.updated_at.desc())))
    graph = await session.scalar(select(LearningGraph).where(LearningGraph.space_id == space_id))
    project = await require_entity(session, Project, space.project_id)
    learning_items = list(await session.scalars(
        select(LearningGraph)
        .join(LearningGraphAssociation, LearningGraphAssociation.graph_id == LearningGraph.id)
        .where(
            LearningGraphAssociation.space_id == space_id,
            LearningGraph.workspace_id == project.workspace_id,
            LearningGraph.space_id.is_(None),
        )
        .order_by(LearningGraph.updated_at.desc(), LearningGraph.id)
    ))
    task_items = list(await session.scalars(
        select(Task)
        .join(TaskAssociation, TaskAssociation.task_id == Task.id)
        .where(
            TaskAssociation.space_id == space_id,
            Task.workspace_id == project.workspace_id,
            *manual_task_scope(),
        )
        .order_by(Task.updated_at.desc(), Task.id)
    ))
    materials = list(await session.scalars(select(Material).join(SpaceMaterial).where(SpaceMaterial.space_id == space_id)))
    practices = list(await session.scalars(select(Practice).where(Practice.space_id == space_id)))
    tasks = list(await session.scalars(select(Task).where(Task.space_id == space_id)))
    proposals = list(await session.scalars(select(Proposal).where(Proposal.space_id == space_id)))
    artifacts = list(await session.scalars(select(Artifact).where(Artifact.origin_space_id == space_id)))
    from src.materials.access import material_values

    visible_materials = await visible_content(session, "material", materials)
    return {**await content_overview(session, space.project_id, space_id=space_id),
            "space": serialize(space), "sessions": [serialize(x) for x in await visible_content(session, "session", sessions)],
            "graph": serialize(graph) if graph else None, "materials": await material_values(session, visible_materials),
            "learning_items": [serialize(x) for x in learning_items],
            "task_items": [serialize(x) for x in task_items],
            "practices": await serialize_public_practices(session, practices), "proposals": [serialize(x) for x in await visible_content(session, "proposal", proposals)],
            "tasks": [serialize(x) for x in await visible_content(session, "task", tasks)],
            "artifacts": [serialize(x) for x in await visible_content(session, "artifact", artifacts, action="share")]}
