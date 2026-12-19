import hashlib
import logging
from pathlib import Path

from fastapi import APIRouter, Request, Response
from pydantic import Field
from sqlalchemy import or_, select, update
from starlette.concurrency import run_in_threadpool

from src.content_sharing import content_overview, refresh_content_retention, require_owned_project
from src.database import write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.identity.service import ensure_identity
from src.lifecycle.access import require_content_access, visible_content, visible_runs
from src.lifecycle.graph import build_project_impact
from src.lifecycle.state import transition as transition_lifecycle
from src.models import (
    Approval,
    Artifact,
    ArtifactVersion,
    ContentRetention,
    ExecutionRun,
    LearningGraph,
    LearningGraphAssociation,
    LearningGraphVersion,
    LearningNode,
    Material,
    MemoryCandidate,
    MemoryEntry,
    Practice,
    Project,
    Proposal,
    RuntimeState,
    Session,
    Space,
    SpaceArtifact,
    Task,
    TaskAssociation,
    UsageRecord,
    manual_task_scope,
)
from src.projects.service import InputModel, Title, remove_project_files, require_entity
from src.serialization import serialize

router = APIRouter(tags=["projects"])
logger = logging.getLogger(__name__)


@router.get("/projects/{project_id}/lifecycle-impact")
async def project_lifecycle_impact(project_id: str, session: SessionDep, request: Request, operation: str = "request_delete"):
    """Read-only lifecycle dependency preview; no state or file mutation."""
    return await build_project_impact(session, project_id, operation, Path(request.app.state.settings.data_dir))


class ProjectCreate(InputModel):
    title: Title
    goal: str = Field(default="", max_length=100_000)
    description: str = Field(default="", max_length=100_000)
    workspace_id: str | None = None


class ProjectPatch(InputModel):
    title: Title | None = None
    goal: str | None = Field(default=None, max_length=100_000)
    description: str | None = Field(default=None, max_length=100_000)
    stage: str | None = None
    status: str | None = None


class LifecycleChange(InputModel):
    state: str
    expected_lifecycle_revision: int = Field(ge=1)
    dependency_digest: str = Field(min_length=64, max_length=64)


class ArtifactCreate(InputModel):
    title: Title
    content: str = Field(min_length=1, max_length=200_000)
    origin_space_id: str | None = None
    session_id: str | None = None
    node_id: str | None = None


class ArtifactVersionCreate(InputModel):
    content: str = Field(min_length=1, max_length=200_000)
    expected_version: int = Field(ge=1)


def _space(name: str, project_id: str, capabilities: list[str], preset: str) -> Space:
    return Space(project_id=project_id, name=name, capabilities=capabilities, preset=preset)


async def _initialize_learning_graph(session, space: Space):
    exists = await session.scalar(select(LearningGraph.id).where(LearningGraph.space_id == space.id))
    if not exists:
        project = await require_entity(session, Project, space.project_id)
        session.add(LearningGraph(space_id=space.id, workspace_id=project.workspace_id,
                                  title=project.title, goal="", origin="unknown", active_version_id=None))


@router.get("/projects")
async def list_projects(session: SessionDep):
    _user, workspace = await ensure_identity(session)
    rows = await session.scalars(
        select(Project).where(Project.workspace_id == workspace.id).order_by(Project.created_at)
    )
    await session.commit()
    return [serialize(row) for row in rows]


@router.post("/projects", status_code=201)
async def create_project(payload: ProjectCreate, session: SessionDep):
    _user, workspace = await ensure_identity(session)
    workspace_id = payload.workspace_id or workspace.id
    if workspace_id != workspace.id:
        raise AppError("NOT_FOUND", "Workspace was not found.", 404)
    project = Project(workspace_id=workspace_id, title=payload.title, goal=payload.goal,
                      description=payload.description, stage="learning", status="active")
    session.add(project)
    await session.flush()
    learn = _space("学习", project.id, ["learning", "reading"], "learning")
    work = _space("工作", project.id, ["work", "reading"], "work")
    session.add_all([learn, work])
    await session.flush()
    await _initialize_learning_graph(session, learn)
    await session.commit()
    return serialize(project)


@router.get("/projects/{project_id}")
async def get_project(project_id: str, session: SessionDep):
    return serialize(await require_owned_project(session, project_id))


@router.patch("/projects/{project_id}")
async def patch_project(project_id: str, payload: ProjectPatch, session: SessionDep):
    if payload.status is not None:
        from src.memory.service import MemoryLease

        async with MemoryLease(session.bind), write_transaction(session):
            return await _patch_project(project_id, payload, session)
    async with write_transaction(session):
        return await _patch_project(project_id, payload, session)


async def _patch_project(project_id, payload, session):
    project = await require_owned_project(session, project_id)
    fields = payload.model_dump(exclude_unset=True)
    if getattr(project, "lifecycle_state", "active") != "active":
        raise AppError("CONTEXT_UNAVAILABLE", "当前 Project 生命周期不允许修改。", 409)
    allowed = {"learning", "exploration", "prototype", "work", "completed"}
    statuses = {"active", "paused", "completed"}
    if fields.get("stage") is not None and fields["stage"] not in allowed:
        raise AppError("INPUT_INVALID", "Unsupported project stage.", 422)
    if fields.get("status") is not None and fields["status"] not in statuses:
        raise AppError("INPUT_INVALID", "Unsupported project status.", 422)
    for key, value in fields.items():
        if value is None:
            raise AppError("INPUT_INVALID", "Project fields cannot be null.", 422)
        setattr(project, key, value)
    await session.commit()
    return serialize(project)


@router.post("/projects/{project_id}/lifecycle")
async def change_project_lifecycle(project_id: str, payload: LifecycleChange, request: Request, session: SessionDep):
    from src.memory.service import MemoryLease

    async with MemoryLease(session.bind), write_transaction(session):
        return await _change_project_lifecycle(project_id, payload, request, session)


async def _change_project_lifecycle(project_id, payload, request, session):
    project = await require_owned_project(session, project_id)
    changed = await transition_lifecycle(
        session,
        entity=project,
        kind="project",
        operation_id=project_id,
        target=payload.state,
        expected_revision=payload.expected_lifecycle_revision,
        dependency_digest=payload.dependency_digest,
        data_dir=Path(request.app.state.settings.data_dir),
    )
    return serialize(changed)


@router.delete("/projects/{project_id}", status_code=204)
async def delete_project(project_id: str, request: Request, session: SessionDep):
    from src.memory.service import MemoryLease

    async with MemoryLease(session.bind), write_transaction(session):
        project = await require_owned_project(session, project_id)
        await refresh_content_retention(session)
        retained = list(await session.scalars(select(ContentRetention).where(
            ContentRetention.source_project_id == project_id,
        ).limit(20)))
        if retained:
            names = {"material": "材料", "session": "会话", "evidence": "学习证据", "artifact": "成果", "graph": "学习地图"}
            kinds = "、".join(names[kind] for kind in sorted({row.kind for row in retained}))
            raise AppError("CONTENT_RETAINED", f"此项目保存着需要保留的内容或历史记录（{kinds}），暂不能删除。移除关联不会删除原内容。", 409)
        active = await session.scalar(select(ExecutionRun.id).where(
            ExecutionRun.project_id == project_id,
            ExecutionRun.status.in_(["queued", "running", "awaiting_approval", "awaiting_review"]),
        ))
        if active:
            raise AppError("RUN_ACTIVE", "Cancel active runs and review pending work before deleting this project.", 409)
        material_ids = list(await session.scalars(select(Material.id).where(Material.project_id == project_id)))
        runs = list(await session.scalars(select(ExecutionRun).where(ExecutionRun.project_id == project_id)))
        run_ids = [run.id for run in runs]
        run_id_set = set(run_ids)
        for record in await session.scalars(select(UsageRecord).where(UsageRecord.project_id == project_id)):
            record.request_payload, record.response_payload = {}, {}
        for credential in await session.scalars(select(RuntimeState).where(RuntimeState.key.like("gateway:%"))):
            if credential.value.get("run_id") in run_id_set:
                await session.delete(credential)
        await session.execute(update(MemoryEntry).where(
            MemoryEntry.project_id == project_id, MemoryEntry.layer == "personal", MemoryEntry.deleted.is_(False)
        ).values(project_id=None))
        await session.delete(project)
    config = request.app.state.settings
    try:
        pending = await run_in_threadpool(remove_project_files, Path(config.data_dir), material_ids, run_ids)
    except Exception as exc:
        logger.warning(
            "Project file cleanup aborted after DB deletion: project_id=%s error=%s",
            project_id,
            type(exc).__name__,
        )
    else:
        if pending:
            logger.warning(
                "Project file cleanup left pending items after DB deletion: project_id=%s pending=%s",
                project_id,
                pending,
            )
    return Response(status_code=204)


@router.get("/projects/{project_id}/overview")
async def overview(project_id: str, session: SessionDep, request: Request):
    project = await require_owned_project(session, project_id)
    spaces = list(await session.scalars(select(Space).where(Space.project_id == project_id).order_by(Space.created_at)))
    sessions = list(await session.scalars(select(Session).where(Session.project_id == project_id).order_by(Session.updated_at.desc()).limit(12)))
    graphs = list(await session.scalars(select(LearningGraph).join(Space).where(Space.project_id == project_id)))
    learning_items = list(await session.scalars(
        select(LearningGraph)
        .join(LearningGraphAssociation, LearningGraphAssociation.graph_id == LearningGraph.id)
        .outerjoin(Space, LearningGraphAssociation.space_id == Space.id)
        .where(
            LearningGraph.workspace_id == project.workspace_id,
            LearningGraph.space_id.is_(None),
            or_(LearningGraphAssociation.project_id == project_id, Space.project_id == project_id),
        )
        .distinct()
        .order_by(LearningGraph.updated_at.desc(), LearningGraph.id)
    ))
    task_items = list(await session.scalars(
        select(Task)
        .join(TaskAssociation, TaskAssociation.task_id == Task.id)
        .outerjoin(Space, TaskAssociation.space_id == Space.id)
        .where(
            Task.workspace_id == project.workspace_id,
            *manual_task_scope(),
            or_(TaskAssociation.project_id == project_id, Space.project_id == project_id),
        )
        .distinct()
        .order_by(Task.updated_at.desc(), Task.id)
    ))
    materials = list(await session.scalars(select(Material).where(Material.project_id == project_id)))
    practices = list(await session.scalars(select(Practice).where(Practice.project_id == project_id)))
    tasks = list(await session.scalars(select(Task).where(Task.project_id == project_id)))
    artifacts = list(await session.scalars(select(Artifact).where(Artifact.project_id == project_id)))
    proposals = list(await session.scalars(select(Proposal).where(Proposal.project_id == project_id)))
    runs = list(await session.scalars(select(ExecutionRun).where(ExecutionRun.project_id == project_id)
                                      .order_by(ExecutionRun.created_at.desc()).limit(100)))
    candidates = list(await session.scalars(select(MemoryCandidate).where(
        MemoryCandidate.project_id == project_id, MemoryCandidate.status == "pending")))
    drafts = list(await session.scalars(
        select(LearningGraphVersion)
        .join(LearningGraph, LearningGraphVersion.graph_id == LearningGraph.id)
        .join(Space, LearningGraph.space_id == Space.id)
        .where(Space.project_id == project_id, LearningGraphVersion.status == "draft")
    ))
    approvals = list(await session.scalars(select(Approval).join(ExecutionRun).where(
        ExecutionRun.project_id == project_id, Approval.status == "pending"
    )))
    user, workspace = await ensure_identity(session)
    memories = list(await session.scalars(select(MemoryEntry).where(
        MemoryEntry.workspace_id == workspace.id, MemoryEntry.deleted.is_(False), MemoryEntry.status == "confirmed",
        ((MemoryEntry.project_id == project_id) | ((MemoryEntry.layer == "personal") & (MemoryEntry.user_id == user.id)))
    )))
    from src.materials.access import material_values
    from src.memory.router import memory_value

    visible_materials = await visible_content(session, "material", materials)
    return {**await content_overview(session, project_id),
            "project": serialize(project), "spaces": [serialize(x) for x in spaces],
            "recent_sessions": [serialize(x) for x in await visible_content(session, "session", sessions)], "graphs": [serialize(x) for x in graphs],
            "learning_items": [serialize(x) for x in learning_items],
            "task_items": [serialize(x) for x in task_items],
            "materials": await material_values(session, visible_materials), "practices": [serialize(x) for x in practices],
            "tasks": [serialize(x) for x in await visible_content(session, "task", tasks)], "proposals": [serialize(x) for x in await visible_content(session, "proposal", proposals)],
            "runs": [serialize(x) for x in await visible_runs(session, runs)], "artifacts": [serialize(x) for x in await visible_content(session, "artifact", artifacts, action="share")],
            "memory_candidates": [serialize(x) for x in candidates], "memory_entries": [
                await memory_value(session, entry, data_dir=request.app.state.settings.data_dir) for entry in memories],
            "pending_approvals": [serialize(x) for x in approvals],
            "pending_items": [{"type": "memory_candidate", "id": x.id} for x in candidates]
                + [{"type": "graph_version", "id": x.id} for x in drafts]
                + [{"type": "approval", "id": x.id} for x in approvals]}


@router.get("/projects/{project_id}/artifacts")
async def list_artifacts(project_id: str, session: SessionDep):
    await require_owned_project(session, project_id)
    rows = await session.scalars(select(Artifact).where(
        Artifact.project_id == project_id, Artifact.visibility == "project"
    ).order_by(Artifact.updated_at.desc()))
    result = []
    for item in await visible_content(session, "artifact", rows, action="share"):
        value = serialize(item)
        value["current_version"] = serialize(await session.get(ArtifactVersion, item.current_version_id)) if item.current_version_id else None
        result.append(value)
    return result


@router.post("/projects/{project_id}/artifacts", status_code=201)
async def create_artifact(project_id: str, payload: ArtifactCreate, session: SessionDep):
    await require_owned_project(session, project_id, active=True)
    space = await session.get(Space, payload.origin_space_id) if payload.origin_space_id else None
    theme = await session.get(Session, payload.session_id) if payload.session_id else None
    node = await session.get(LearningNode, payload.node_id) if payload.node_id else None
    if space and space.project_id != project_id:
        raise AppError("CONTEXT_UNAVAILABLE", "Artifact Space belongs to another project.", 404)
    if theme and (theme.project_id != project_id or (space and theme.space_id != space.id)):
        raise AppError("CONTEXT_UNAVAILABLE", "Artifact Session must use its origin Space.", 409)
    if theme:
        await require_content_access(session, "session", theme, action="reference")
    if node and node.project_id != project_id:
        raise AppError("CONTEXT_UNAVAILABLE", "Artifact node belongs to another project.", 404)
    content_hash = hashlib.sha256(payload.content.encode("utf-8")).hexdigest()
    artifact = Artifact(project_id=project_id, origin_space_id=space.id if space else theme.space_id if theme else None,
        session_id=theme.id if theme else None, task_id=None, node_id=node.id if node else None,
        source_run_id=None, creator_kind="user", creator_user_id=None, kind="note", title=payload.title,
        status="accepted", visibility="project")
    session.add(artifact)
    await session.flush()
    version = ArtifactVersion(artifact_id=artifact.id, version=1, content=payload.content,
        file_relpath=None, content_hash=content_hash, source_run_id=None)
    session.add(version)
    await session.flush()
    artifact.current_version_id = version.id
    if artifact.origin_space_id:
        session.add(SpaceArtifact(space_id=artifact.origin_space_id, artifact_id=artifact.id))
    await session.commit()
    return {**serialize(artifact), "current_version": serialize(version)}


@router.get("/artifacts/{artifact_id}/versions")
async def list_artifact_versions(artifact_id: str, session: SessionDep):
    artifact = await require_entity(session, Artifact, artifact_id)
    await require_owned_project(session, artifact.project_id)
    await require_content_access(session, "artifact", artifact)
    rows = await session.scalars(select(ArtifactVersion).where(
        ArtifactVersion.artifact_id == artifact_id
    ).order_by(ArtifactVersion.version.desc()))
    return [serialize(row) for row in rows]


@router.post("/artifacts/{artifact_id}/versions", status_code=201)
async def create_artifact_version(artifact_id: str, payload: ArtifactVersionCreate, session: SessionDep):
    artifact = await require_entity(session, Artifact, artifact_id)
    await require_owned_project(session, artifact.project_id, active=True)
    await require_content_access(session, "artifact", artifact, action="write")
    current = await session.get(ArtifactVersion, artifact.current_version_id) if artifact.current_version_id else None
    if current and current.version == payload.expected_version and current.content == payload.content:
        return serialize(current)
    if not current or current.version != payload.expected_version:
        raise AppError("VERSION_CONFLICT", "Artifact changed in another view.", 409)
    next_version = current.version + 1
    content_hash = hashlib.sha256(payload.content.encode("utf-8")).hexdigest()
    version = ArtifactVersion(artifact_id=artifact.id, version=next_version, content=payload.content,
        file_relpath=None, content_hash=content_hash, source_run_id=None)
    session.add(version)
    await session.flush()
    artifact.current_version_id = version.id
    await session.commit()
    return serialize(version)
