from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.config import settings
from src.dependencies import SessionDep
from src.errors import AppError
from src.memory.router import Decision
from src.models import ExecutionRun, Material, Project, Proposal, Task, utcnow
from src.projects.service import InputModel, Text, Title, lock_project, require_entity
from src.serialization import serialize
from src.work import service

router = APIRouter(tags=["work"])


class ProposalCreate(InputModel):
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


class ProposalGenerate(InputModel):
    goal: Text
    material_id: str | None = None


class LaunchInput(InputModel):
    permission_level: Literal[0, 1] = 0


class AcceptInput(InputModel):
    apply: Literal[True]


async def validate_material(session, project_id, material_id):
    if material_id:
        material = await require_entity(session, Material, material_id)
        if material.project_id != project_id:
            raise AppError("PROJECT_MISMATCH", "Material belongs to another project", 400)


@router.post("/projects/{project_id}/proposals", status_code=201, summary="Create a manual proposal")
async def create_proposal(project_id: str, payload: ProposalCreate, session: SessionDep) -> dict:
    await require_entity(session, Project, project_id)
    await validate_material(session, project_id, payload.material_id)
    proposal = Proposal(project_id=project_id, **payload.model_dump())
    session.add(proposal)
    await session.commit()
    return serialize(proposal)


@router.post(
    "/projects/{project_id}/proposals/generate", status_code=201, summary="Queue a research proposal"
)
async def generate_proposal(project_id: str, payload: ProposalGenerate, session: SessionDep) -> dict:
    from src.runtime.queue import create_run

    await require_entity(session, Project, project_id)
    await validate_material(session, project_id, payload.material_id)
    run = await create_run(session, project_id, "proposal", payload.model_dump())
    await session.commit()
    return serialize(run)


@router.patch("/proposals/{proposal_id}", summary="Edit a draft proposal")
async def patch_proposal(proposal_id: str, payload: ProposalPatch, session: SessionDep) -> dict:
    proposal = await require_entity(session, Proposal, proposal_id)
    await lock_project(session, proposal.project_id)
    await session.refresh(proposal)
    if proposal.status != "draft":
        raise AppError("PROPOSAL_LOCKED", "Only draft proposals can be edited", 409)
    fields = payload.model_dump(exclude_unset=True)
    if any(value is None for key, value in fields.items() if key != "material_id"):
        raise AppError("INVALID_INPUT", "Proposal content fields cannot be null")
    await validate_material(session, proposal.project_id, fields.get("material_id"))
    if fields and any(getattr(proposal, key) != value for key, value in fields.items()):
        for key, value in fields.items():
            setattr(proposal, key, value)
        proposal.version += 1
    await session.commit()
    return serialize(proposal)


@router.post("/proposals/{proposal_id}/decision", summary="Confirm a proposal into one task or reject it")
async def decide_proposal(proposal_id: str, payload: Decision, session: SessionDep) -> dict:
    proposal = await require_entity(session, Proposal, proposal_id)
    await lock_project(session, proposal.project_id)
    await session.refresh(proposal)
    desired = "confirmed" if payload.decision == "confirm" else "rejected"
    if proposal.status == "draft":
        proposal.status = desired
    elif proposal.status != desired:
        raise AppError("DECISION_CONFLICT", "This proposal already has a different decision", 409)
    task = await session.scalar(select(Task).where(Task.proposal_id == proposal_id))
    if desired == "confirmed" and task is None:
        task = Task(
            project_id=proposal.project_id,
            proposal_id=proposal_id,
            title=proposal.title,
            instructions="\n\n".join(
                part
                for part in [
                    proposal.goal,
                    proposal.background,
                    proposal.hypothesis,
                    proposal.method,
                    proposal.risks,
                ]
                if part
            ),
            acceptance_criteria=proposal.acceptance_criteria,
        )
        session.add(task)
    await session.commit()
    return {"proposal": serialize(proposal), "tasks": [serialize(task)] if task else []}


@router.post("/tasks/{task_id}/runs", status_code=201, summary="Queue an isolated coding task")
async def launch_task(task_id: str, payload: LaunchInput, session: SessionDep) -> dict:
    from src.runtime.queue import create_run

    task = await require_entity(session, Task, task_id)
    await lock_project(session, task.project_id)
    await session.refresh(task)
    if task.status == "done":
        raise AppError("TASK_COMPLETE", "Task was already accepted", 409)
    active = await session.scalar(
        select(ExecutionRun.id).where(
            ExecutionRun.task_id == task_id,
            ExecutionRun.status.in_(["queued", "running", "awaiting_approval", "awaiting_review"]),
        )
    )
    if active:
        raise AppError("RUN_ACTIVE", "Review or cancel the existing task run before launching another", 409)
    run = await create_run(
        session, task.project_id, "coding", {}, task_id=task_id, permission_level=payload.permission_level
    )
    await session.commit()
    return serialize(run)


@router.post("/runs/{run_id}/accept", summary="Accept reviewed work and apply conflict checked file changes")
async def accept_run(run_id: str, payload: AcceptInput, request: Request, session: SessionDep) -> dict:
    from src.runtime.queue import add_event

    run = await require_entity(session, ExecutionRun, run_id)
    await lock_project(session, run.project_id)
    await session.refresh(run)
    if run.kind != "coding" or not run.task_id:
        raise AppError("INVALID_RUN", "Only coding tasks have source files to accept", 409)
    if run.status == "succeeded" and run.result.get("applied"):
        await session.commit()
        return serialize(run)
    if run.status != "awaiting_review" or run.cancel_requested:
        raise AppError("RUN_NOT_REVIEWABLE", "Run is not awaiting review", 409)
    task = await require_entity(session, Task, run.task_id)
    proposal = await require_entity(session, Proposal, task.proposal_id)
    if not proposal.material_id:
        raise AppError("SOURCE_MISSING", "The task has no imported source material", 409)
    material = await require_entity(session, Material, proposal.material_id)
    configuration = getattr(request.app.state, "settings", settings)
    application = await run_in_threadpool(
        service.prepare_application, run, material, Path(configuration.data_dir)
    )
    await run_in_threadpool(service.apply_application, application)
    run.result = {
        **run.result,
        "applied": True,
        "accepted_at": utcnow(),
        "applied_files": [change.path for change in application.changes],
        "backup_path": str(application.backup_dir),
    }
    run.status = "succeeded"
    task.status = "done"
    try:
        await add_event(session, run.id, "accepted", {"applied_files": run.result["applied_files"]})
        await session.commit()
    except SQLAlchemyError:
        await session.rollback()
        await run_in_threadpool(application.rollback)
        raise
    return serialize(run)
