import hashlib
import json
import logging
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import Field, StrictBool, field_validator, model_validator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from src.agents.context import freeze_context
from src.agents.registry import resolve_agent
from src.config import settings
from src.content_sharing import require_owned_project, require_owned_space
from src.database import write_transaction
from src.dependencies import SessionDep
from src.errors import AppError
from src.identity.service import ensure_identity
from src.lifecycle.access import require_content_access, require_run_access, visible_content
from src.models import (
    Artifact,
    ArtifactVersion,
    ExecutionRun,
    Material,
    Project,
    Proposal,
    Session,
    Space,
    SpaceArtifact,
    Task,
    TaskAssociation,
    manual_task_scope,
    utcnow,
)
from src.projects.service import InputModel, Text, Title, lock_project, require_entity
from src.runtime.queue import add_event, create_run
from src.serialization import serialize
from src.work import service

logger = logging.getLogger(__name__)
router = APIRouter(tags=["work"])

ManualStatus = Literal["planned", "in_progress", "completed"]


class WorkItemCreate(InputModel):
    title: Title
    instructions: str = Field(default="", max_length=100_000)
    acceptance_criteria: str = Field(default="", max_length=100_000)
    status: ManualStatus = "planned"


class WorkItemPatch(InputModel):
    title: Title | None = None
    instructions: str | None = Field(default=None, max_length=100_000)
    acceptance_criteria: str | None = Field(default=None, max_length=100_000)
    status: ManualStatus | None = None
    expected_revision: int = Field(ge=1, strict=True)

    @field_validator("title", "instructions", "acceptance_criteria", "status")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("Work item fields cannot be null.")
        return value


def _manual_scope(workspace_id):
    return (Task.workspace_id == workspace_id, *manual_task_scope())


async def _manual_item(session, item_id, workspace_id):
    item = await session.scalar(select(Task).where(Task.id == item_id, *_manual_scope(workspace_id)))
    if item is None:
        raise AppError("NOT_FOUND", "Work item not found.", 404)
    return item


@router.get("/work-items")
async def list_work_items(session: SessionDep):
    _user, workspace = await ensure_identity(session)
    items = list(await session.scalars(select(Task).where(*_manual_scope(workspace.id))
                                      .order_by(Task.updated_at.desc(), Task.id)))
    await session.commit()
    return [serialize(item) for item in items]


@router.post("/work-items", status_code=201)
async def create_work_item(payload: WorkItemCreate, session: SessionDep):
    _user, workspace = await ensure_identity(session)
    item = Task(workspace_id=workspace.id, project_id=None, space_id=None, proposal_id=None,
                session_id=None, creation_kind="manual", origin="work", revision=1,
                **payload.model_dump())
    session.add(item)
    await session.commit()
    return serialize(item)


@router.post("/spaces/{space_id}/tasks", status_code=201)
async def create_space_task(space_id: str, payload: WorkItemCreate, session: SessionDep):
    async with write_transaction(session):
        return await _create_space_task(space_id, payload, session)


async def _create_space_task(space_id: str, payload: WorkItemCreate, session: SessionDep):
    space = await require_owned_space(session, space_id, active=True)
    _user, workspace = await ensure_identity(session)
    item = Task(workspace_id=workspace.id, project_id=None, space_id=None, proposal_id=None,
                session_id=None, creation_kind="manual", origin="work", revision=1,
                **payload.model_dump())
    session.add(item)
    await session.flush()
    session.add(TaskAssociation(task_id=item.id, space_id=space.id))
    await session.commit()
    return serialize(item)


@router.get("/work-items/{item_id}")
async def get_work_item(item_id: str, session: SessionDep):
    _user, workspace = await ensure_identity(session)
    item = await _manual_item(session, item_id, workspace.id)
    await session.commit()
    return serialize(item)


@router.patch("/work-items/{item_id}")
async def patch_work_item(item_id: str, payload: WorkItemPatch, session: SessionDep):
    _user, workspace = await ensure_identity(session)
    fields = payload.model_dump(exclude_unset=True, exclude={"expected_revision"})
    result = await session.execute(update(Task).where(
        Task.id == item_id, *_manual_scope(workspace.id), Task.revision == payload.expected_revision,
    ).values(**fields, revision=Task.revision + 1, updated_at=utcnow())
        .execution_options(synchronize_session=False))
    if result.rowcount != 1:
        await _manual_item(session, item_id, workspace.id)
        raise AppError("REVISION_CONFLICT", "Work item was changed; reload before saving.", 409)
    item = await _manual_item(session, item_id, workspace.id)
    await session.commit()
    return serialize(item)


class WorkAssociationCreate(InputModel):
    project_id: str | None = Field(default=None, min_length=1, max_length=36)
    space_id: str | None = Field(default=None, min_length=1, max_length=36)

    @model_validator(mode="after")
    def exactly_one_target(self):
        if (self.project_id is None) == (self.space_id is None):
            raise ValueError("Provide exactly one Project or Space association target.")
        return self


async def _serialize_work_association(session, association: TaskAssociation):
    result = serialize(association)
    if association.project_id is not None:
        project = await session.get(Project, association.project_id)
        result.update(project_title=project.title if project else "", space_name=None)
    else:
        space = await session.get(Space, association.space_id)
        project = await session.get(Project, space.project_id) if space else None
        result.update(
            project_id=project.id if project else None,
            project_title=project.title if project else "",
            space_name=space.name if space else "",
        )
    return result


@router.get("/work-items/{item_id}/associations")
async def list_work_associations(item_id: str, session: SessionDep):
    _user, workspace = await ensure_identity(session)
    item = await _manual_item(session, item_id, workspace.id)
    associations = list(await session.scalars(
        select(TaskAssociation).where(TaskAssociation.task_id == item.id)
        .order_by(TaskAssociation.created_at, TaskAssociation.id)
    ))
    result = [await _serialize_work_association(session, association) for association in associations]
    await session.commit()
    return result


@router.post("/work-items/{item_id}/associations", status_code=201)
async def create_work_association(item_id: str, payload: WorkAssociationCreate, session: SessionDep):
    _user, workspace = await ensure_identity(session)
    item = await _manual_item(session, item_id, workspace.id)
    project_id = payload.project_id
    space_id = payload.space_id
    if project_id is not None:
        project = await require_entity(session, Project, project_id)
        if project.workspace_id != workspace.id:
            raise AppError("NOT_FOUND", "Project not found.", 404)
    else:
        space = await require_entity(session, Space, space_id)
        project = await require_entity(session, Project, space.project_id)
        if project.workspace_id != workspace.id:
            raise AppError("NOT_FOUND", "Space not found.", 404)

    association = TaskAssociation(task_id=item.id, project_id=project_id, space_id=space_id)
    task_id = item.id
    session.add(association)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        existing = await session.scalar(select(TaskAssociation.id).where(
            TaskAssociation.task_id == task_id,
            TaskAssociation.project_id == project_id,
            TaskAssociation.space_id == space_id,
        ))
        if existing:
            raise AppError(
                "WORK_ASSOCIATION_EXISTS",
                "This Work item is already associated with that target.",
                409,
            ) from exc
        if project_id is not None:
            if await session.get(Project, project_id) is None:
                raise AppError("NOT_FOUND", "Project not found.", 404) from exc
        elif await session.get(Space, space_id) is None:
            raise AppError("NOT_FOUND", "Space not found.", 404) from exc
        raise AppError(
            "WORK_ASSOCIATION_CONFLICT",
            "The association target changed; reload and try again.",
            409,
        ) from exc
    return await _serialize_work_association(session, association)


@router.delete("/work-items/{item_id}/associations/{association_id}", status_code=204)
async def delete_work_association(item_id: str, association_id: str, session: SessionDep):
    _user, workspace = await ensure_identity(session)
    item = await _manual_item(session, item_id, workspace.id)
    association = await session.scalar(select(TaskAssociation).where(
        TaskAssociation.id == association_id,
        TaskAssociation.task_id == item.id,
    ))
    if association is None:
        raise AppError("NOT_FOUND", "Work association not found.", 404)
    await session.delete(association)
    await session.commit()
    return Response(status_code=204)


class ProposalCreate(InputModel):
    space_id: str | None = None
    session_id: str | None = None
    title: Title
    goal: Text
    background: str = Field(default="", max_length=100_000)
    hypothesis: str = Field(default="", max_length=100_000)
    method: str = Field(default="", max_length=100_000)
    risks: str = Field(default="", max_length=100_000)
    acceptance_criteria: Text
    material_id: str | None = None


class ProposalPatch(InputModel):
    title: Title | None = None
    goal: Text | None = None
    background: str | None = Field(default=None, max_length=100_000)
    hypothesis: str | None = Field(default=None, max_length=100_000)
    method: str | None = Field(default=None, max_length=100_000)
    risks: str | None = Field(default=None, max_length=100_000)
    acceptance_criteria: Text | None = None
    material_id: str | None = None
    delivery_space_id: str | None = None
    expected_version: int | None = Field(default=None, ge=1)


class ProposalGenerate(InputModel):
    goal: Text
    material_id: str | None = None
    space_id: str | None = None
    session_id: str | None = None


class ProposalDecision(InputModel):
    decision: str
    expected_version: int = Field(ge=1)
    delivery_space_id: str | None = None


class LaunchInput(InputModel):
    permission_level: int = Field(default=0, ge=0, le=1)
    network_enabled: StrictBool = True
    session_id: str | None = None


class AcceptInput(InputModel):
    apply: bool


async def _source_space(session, project_id: str, space_id: str | None):
    if space_id:
        space = await require_owned_space(session, space_id, active=True)
        if space.project_id != project_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Source Space belongs to another project.", 404)
        return space
    return await session.scalar(select(Space).where(
        Space.project_id == project_id, Space.status == "active", Space.lifecycle_state == "active",
    ).order_by(Space.created_at))


async def _validate_material(session, project_id, material_id):
    if material_id:
        material = await require_entity(session, Material, material_id)
        if material.project_id != project_id:
            raise AppError("CONTEXT_UNAVAILABLE", "Material belongs to another project.", 404)
        if str(material.source_path).startswith("upload:"):
            raise AppError(
                "UPLOADED_SOURCE_NOT_WRITABLE",
                "Uploaded materials are read-only and cannot be used as a Work Coding source.",
                409,
            )
        await require_content_access(session, "material", material, action="reference")
        return material
    return None


async def _work_space(session, project_id: str, space_id: str):
    space = await require_owned_space(session, space_id, active=True)
    if space.project_id != project_id or "work" not in space.capabilities or space.status != "active":
        raise AppError("CONTEXT_UNAVAILABLE", "Choose an active Work Space in this project.", 409)
    return space


@router.post("/projects/{project_id}/proposals", status_code=201)
async def create_proposal(project_id: str, payload: ProposalCreate, session: SessionDep):
    async with write_transaction(session):
        return await _create_proposal(project_id, payload, session)


async def _create_proposal(project_id: str, payload: ProposalCreate, session: SessionDep):
    await require_owned_project(session, project_id, active=True)
    source = await _source_space(session, project_id, payload.space_id)
    if not source:
        raise AppError("NOT_FOUND", "Project has no Space.", 409)
    await _validate_material(session, project_id, payload.material_id)
    theme = await session.get(Session, payload.session_id) if payload.session_id else None
    if theme and (theme.project_id != project_id or theme.space_id != source.id):
        raise AppError("CONTEXT_UNAVAILABLE", "Proposal Session must remain in its source Space.", 409)
    if theme:
        await require_content_access(session, "session", theme, action="reference")
    proposal = Proposal(project_id=project_id, space_id=source.id, session_id=theme.id if theme else None,
        delivery_space_id=None, title=payload.title, goal=payload.goal, background=payload.background,
        hypothesis=payload.hypothesis, method=payload.method, risks=payload.risks,
        acceptance_criteria=payload.acceptance_criteria, material_id=payload.material_id)
    session.add(proposal)
    await session.commit()
    return serialize(proposal)


@router.post("/projects/{project_id}/proposals/generate", status_code=201)
async def generate_proposal(project_id: str, payload: ProposalGenerate, session: SessionDep):
    async with write_transaction(session):
        return await _generate_proposal(project_id, payload, session)


async def _generate_proposal(project_id: str, payload: ProposalGenerate, session: SessionDep):
    project = await require_owned_project(session, project_id, active=True)
    source = await _source_space(session, project_id, payload.space_id)
    if not source or not ("learning" in source.capabilities or "reading" in source.capabilities):
        raise AppError("CONTEXT_UNAVAILABLE", "Choose a learning or reading source Space.", 409)
    await _validate_material(session, project_id, payload.material_id)
    theme = await session.get(Session, payload.session_id) if payload.session_id else None
    if theme and (theme.project_id != project_id or theme.space_id != source.id):
        raise AppError("CONTEXT_UNAVAILABLE", "Session must be in the source Space.", 409)
    snapshot = await freeze_context(session, project_id, source.id, theme.id if theme else None,
                                    source="proposal_generation")
    agent = await resolve_agent(session, "tutor")
    run = await create_run(session, project.id, "proposal", {
        "goal": payload.goal, "material_id": payload.material_id, "space_id": source.id,
        "session_id": theme.id if theme else None,
    }, session_id=theme.id if theme else None, context_snapshot_id=snapshot.id,
       agent_definition_id=agent.id)
    await session.commit()
    return serialize(run)


@router.patch("/proposals/{proposal_id}")
async def patch_proposal(proposal_id: str, payload: ProposalPatch, session: SessionDep):
    async with write_transaction(session):
        return await _patch_proposal(proposal_id, payload, session)


async def _patch_proposal(proposal_id: str, payload: ProposalPatch, session: SessionDep):
    proposal = await require_entity(session, Proposal, proposal_id)
    await require_owned_project(session, proposal.project_id, active=True)
    await lock_project(session, proposal.project_id)
    await session.refresh(proposal)
    await require_content_access(session, "proposal", proposal, action="write")
    if proposal.status != "draft":
        raise AppError("PROPOSAL_LOCKED", "Only draft proposals can be edited.", 409)
    if payload.expected_version is not None and payload.expected_version != proposal.version:
        raise AppError("VERSION_CONFLICT", "Proposal changed in another view.", 409)
    fields = payload.model_dump(exclude_unset=True, exclude={"expected_version"})
    if "material_id" in fields:
        await _validate_material(session, proposal.project_id, fields["material_id"])
    if "delivery_space_id" in fields and fields["delivery_space_id"] is not None:
        await _work_space(session, proposal.project_id, fields["delivery_space_id"])
    for key, value in fields.items():
        if value is None and key not in {"material_id", "delivery_space_id"}:
            raise AppError("INPUT_INVALID", "Proposal fields cannot be null.", 422)
        setattr(proposal, key, value)
    if fields:
        proposal.version += 1
    await session.commit()
    return serialize(proposal)


@router.post("/proposals/{proposal_id}/decision")
async def decide_proposal(proposal_id: str, payload: ProposalDecision, session: SessionDep):
    async with write_transaction(session):
        return await _decide_proposal(proposal_id, payload, session)


async def _decide_proposal(proposal_id: str, payload: ProposalDecision, session: SessionDep):
    proposal = await require_entity(session, Proposal, proposal_id)
    await require_owned_project(session, proposal.project_id, active=True)
    if payload.decision not in {"confirm", "reject"}:
        raise AppError("INPUT_INVALID", "Decision must be confirm or reject.", 422)
    await lock_project(session, proposal.project_id)
    await session.refresh(proposal)
    await require_content_access(session, "proposal", proposal, action="write")
    existing_task = await session.scalar(select(Task).where(Task.proposal_id == proposal.id))
    if proposal.status == ("confirmed" if payload.decision == "confirm" else "rejected"):
        if proposal.version != payload.expected_version:
            raise AppError("VERSION_CONFLICT", "Proposal version differs from the recorded decision.", 409)
        if payload.decision == "confirm" and existing_task:
            if existing_task.space_id != payload.delivery_space_id:
                raise AppError("VERSION_CONFLICT", "Confirmed Proposal is already bound to another delivery Space.", 409)
            return {"proposal": serialize(proposal), "tasks": [serialize(existing_task)]}
        return {"proposal": serialize(proposal), "tasks": []}
    if proposal.status != "draft" or proposal.version != payload.expected_version:
        raise AppError("VERSION_CONFLICT", "Proposal changed in another view.", 409)
    if payload.decision == "reject":
        proposal.status = "rejected"
        await session.commit()
        return {"proposal": serialize(proposal), "tasks": []}
    if not payload.delivery_space_id:
        raise AppError("INPUT_INVALID", "Select a delivery Space before confirming this Proposal.", 422)
    await _validate_material(session, proposal.project_id, proposal.material_id)
    delivery = await _work_space(session, proposal.project_id, payload.delivery_space_id)
    proposal.status, proposal.delivery_space_id = "confirmed", delivery.id
    project = await require_entity(session, Project, proposal.project_id)
    task = Task(project_id=proposal.project_id, space_id=delivery.id,
        workspace_id=project.workspace_id, creation_kind="proposal", origin="proposal", revision=1,
        session_id=proposal.session_id if proposal.space_id == delivery.id else None,
        proposal_id=proposal.id, title=proposal.title,
        instructions="\n\n".join(text for text in [proposal.goal, proposal.background,
            proposal.hypothesis, proposal.method, proposal.risks] if text),
        acceptance_criteria=proposal.acceptance_criteria, status="planned")
    session.add(task)
    await session.commit()
    return {"proposal": serialize(proposal), "tasks": [serialize(task)]}


@router.get("/tasks/{task_id}")
async def get_task(task_id: str, session: SessionDep):
    task = await require_entity(session, Task, task_id)
    if task.creation_kind == "manual":
        _user, workspace = await ensure_identity(session)
        task = await _manual_item(session, task_id, workspace.id)
        await session.commit()
    else:
        await require_owned_project(session, task.project_id)
        await require_content_access(session, "task", task)
    return serialize(task)


@router.post("/tasks/{task_id}/runs", status_code=201)
async def launch_task(task_id: str, payload: LaunchInput, session: SessionDep):
    async with write_transaction(session):
        task = await require_entity(session, Task, task_id)
        if task.creation_kind == "manual":
            _user, workspace = await ensure_identity(session)
            await _manual_item(session, task_id, workspace.id)
            raise AppError("MANUAL_TASK_NOT_EXECUTABLE", "Manual tasks are for task management and cannot launch execution.", 409)
        await require_owned_project(session, task.project_id, active=True)
        await lock_project(session, task.project_id)
        await session.refresh(task)
        await require_content_access(session, "task", task, action="reference")
        proposal = await require_entity(session, Proposal, task.proposal_id)
        if not proposal.material_id:
            raise AppError("SOURCE_MISSING", "执行代码前需要关联本地代码快照，请使用已关联快照的方案。", 409)
        await _validate_material(session, task.project_id, proposal.material_id)
        if task.status == "completed":
            raise AppError("TASK_COMPLETE", "This task has been accepted.", 409)
        active = await session.scalar(select(ExecutionRun.id).where(
            ExecutionRun.task_id == task_id,
            ExecutionRun.status.in_(["queued", "running", "awaiting_approval", "awaiting_review"])))
        if active:
            raise AppError("RUN_ACTIVE", "Review or cancel the existing run first.", 409)
        theme = await session.get(Session, payload.session_id) if payload.session_id else None
        if theme and (theme.project_id != task.project_id or theme.space_id != task.space_id):
            raise AppError("CONTEXT_UNAVAILABLE", "Task Session must use its delivery Space.", 409)
        snapshot = await freeze_context(session, task.project_id, task.space_id, theme.id if theme else None,
            {"kind": "task", "task_id": task.id})
        agent = await resolve_agent(session, "coder")
        run = await create_run(session, task.project_id, "coding", {
            "network_enabled": payload.network_enabled,
        }, task_id=task.id, permission_level=payload.permission_level,
           session_id=theme.id if theme else None, context_snapshot_id=snapshot.id,
           agent_definition_id=agent.id)
    return serialize(run)


@router.post("/runs/{run_id}/accept")
async def accept_run(run_id: str, payload: AcceptInput, request: Request, session: SessionDep):
    async with write_transaction(session):
        return await _accept_run(run_id, payload, request, session)


async def _accept_run(run_id: str, payload: AcceptInput, request: Request, session: SessionDep):
    run = await require_entity(session, ExecutionRun, run_id)
    await require_owned_project(session, run.project_id, active=True)
    await require_run_access(session, run, action="reference")
    if payload.apply is not True or run.kind != "coding" or not run.task_id:
        raise AppError("INVALID_RUN", "Only a reviewed coding task can be applied.", 409)
    await lock_project(session, run.project_id)
    await session.refresh(run)
    if run.status == "succeeded" and run.result.get("applied"):
        return serialize(run)
    if run.status != "awaiting_review" or run.cancel_requested:
        raise AppError("RUN_NOT_REVIEWABLE", "Run is not awaiting user review.", 409)
    task = await require_entity(session, Task, run.task_id)
    proposal = await require_entity(session, Proposal, task.proposal_id)
    if not proposal.material_id:
        raise AppError("SOURCE_MISSING", "Task has no source material to update.", 409)
    material = await require_entity(session, Material, proposal.material_id)
    # Preserve immutable links without copying run-only text into a project-visible artifact.
    evidence = {}
    items = await session.scalars(select(Artifact).where(
        Artifact.source_run_id == run_id, Artifact.project_id == run.project_id,
        Artifact.task_id == task.id, Artifact.kind.in_(("diff", "test_report")),
    ).order_by(Artifact.created_at, Artifact.id))
    for item in await visible_content(session, "artifact", items, action="share"):
        version = await session.get(ArtifactVersion, item.current_version_id) if item.current_version_id else None
        if version and version.artifact_id == item.id and version.source_run_id == run_id:
            evidence[item.kind] = {"artifact_id": item.id, "version_id": version.id, "sha256": version.content_hash}
    configuration = getattr(request.app.state, "settings", settings)
    application = await run_in_threadpool(service.prepare_application, run, material, Path(configuration.data_dir))
    await run_in_threadpool(service.apply_application, application)

    try:
        return await _commit_delivery(session, run, task, application, evidence)
    except SQLAlchemyError:
        await session.rollback()
        async with write_transaction(session):
            persisted = await session.get(ExecutionRun, run_id, populate_existing=True)
            state = await run_in_threadpool(service.reconcile_journal, application.journal_path, persisted)
            if state == "needs_review":
                raise AppError("APPLICATION_NEEDS_REVIEW", "应用结果待人工核对，未强制覆盖源文件。", 409)
        raise


async def _commit_delivery(session, run, task, application, evidence):
    run.result = {**run.result, "applied": True, "accepted_at": utcnow(),
        "applied_files": [change.path for change in application.changes], "backup_path": str(application.backup_dir)}
    run.status, task.status = "succeeded", "completed"
    artifact = Artifact(project_id=run.project_id, origin_space_id=task.space_id,
        session_id=run.session_id, task_id=task.id, node_id=None, source_run_id=run.id,
        creator_kind="agent", creator_user_id=None, kind="work_delivery", title=task.title,
        status="accepted", visibility="project")
    session.add(artifact)
    await session.flush()
    content = json.dumps({"diff": evidence.get("diff"), "tests": evidence.get("test_report"),
                          "applied_files": run.result["applied_files"]}, ensure_ascii=False, sort_keys=True)
    version = ArtifactVersion(artifact_id=artifact.id, version=1, content=content,
        file_relpath=None, content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest(), source_run_id=run.id)
    session.add(version)
    await session.flush()
    artifact.current_version_id = version.id
    session.add(SpaceArtifact(space_id=task.space_id, artifact_id=artifact.id))
    await add_event(session, run.id, "accepted", {"applied_files": run.result["applied_files"], "artifact_id": artifact.id})
    await session.commit()
    # If publication fails after commit, startup reconciles the exact backup path.
    try:
        await run_in_threadpool(service.mark_committed, application.journal_path)
    except (OSError, AppError):
        logger.warning("Application journal finalization pending for run %s", run.id)
    return serialize(run)
