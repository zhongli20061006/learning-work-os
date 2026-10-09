from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import Field
from sqlalchemy import select, update
from starlette.concurrency import run_in_threadpool

from src.dependencies import SessionDep
from src.errors import AppError
from src.memory import service as memory_service
from src.models import (
    Approval,
    Conversation,
    ExecutionRun,
    Exercise,
    LearningState,
    Material,
    MemoryCandidate,
    MemoryEntry,
    Message,
    Project,
    Proposal,
    RoadmapVersion,
    RuntimeState,
    Task,
    UsageRecord,
)
from src.projects.context import ConversationContext, ProjectContext, validate_conversation_context
from src.projects.service import InputModel, Text, Title, remove_project_files, require_entity
from src.serialization import serialize

router = APIRouter(tags=["projects"])


class ProjectCreate(InputModel):
    title: Title
    goal: str = Field(default="", max_length=100_000)


class ProjectPatch(InputModel):
    title: Title | None = None
    goal: str | None = Field(default=None, max_length=100_000)
    stage: Literal["learning", "exploration", "prototype", "work", "completed"] | None = None


class ConversationCreate(InputModel):
    title: Title = "新的对话"
    mode: Literal["learning", "work"] = "learning"
    context: ConversationContext = Field(default_factory=ProjectContext)


class MessageCreate(InputModel):
    content: Text


@router.get("/projects", summary="List projects")
async def list_projects(session: SessionDep) -> list[dict]:
    return [serialize(item) for item in await session.scalars(select(Project).order_by(Project.created_at))]


@router.post("/projects", status_code=201, summary="Create a project")
async def create_project(payload: ProjectCreate, session: SessionDep) -> dict:
    project = Project(**payload.model_dump())
    session.add(project)
    await session.commit()
    return serialize(project)


@router.get("/projects/{project_id}", summary="Get a project")
async def get_project(project_id: str, session: SessionDep) -> dict:
    return serialize(await require_entity(session, Project, project_id))


@router.patch("/projects/{project_id}", summary="Update a project")
async def patch_project(project_id: str, payload: ProjectPatch, session: SessionDep) -> dict:
    project = await require_entity(session, Project, project_id)
    fields = payload.model_dump(exclude_unset=True)
    if any(value is None for value in fields.values()):
        raise AppError("INVALID_INPUT", "Project fields cannot be null")
    for key, value in fields.items():
        setattr(project, key, value)
    await session.commit()
    return serialize(project)


@router.delete("/projects/{project_id}", status_code=204, summary="Delete a project")
async def delete_project(project_id: str, request: Request, session: SessionDep):
    project = await require_entity(session, Project, project_id)
    active = await session.scalar(
        select(ExecutionRun.id).where(
            ExecutionRun.project_id == project_id,
            ExecutionRun.status.in_(["queued", "running", "awaiting_approval"]),
        )
    )
    if active:
        raise AppError("RUN_ACTIVE", "Cancel active runs before deleting this project", 409)
    material_ids = list(
        await session.scalars(select(Material.id).where(Material.project_id == project_id))
    )
    run_ids = list(
        await session.scalars(select(ExecutionRun.id).where(ExecutionRun.project_id == project_id))
    )
    usage_records = list(
        await session.scalars(select(UsageRecord).where(UsageRecord.project_id == project_id))
    )
    for record in usage_records:
        # Retain accounting and dated prices, but erase submitted source and model text.
        record.request_payload = {}
        record.response_payload = {}
    credentials = list(
        await session.scalars(select(RuntimeState).where(RuntimeState.key.like("gateway:%")))
    )
    for credential in credentials:
        if credential.value.get("run_id") in run_ids:
            await session.delete(credential)
    await session.execute(
        update(MemoryEntry)
        .where(
            MemoryEntry.project_id == project_id,
            MemoryEntry.layer == "personal",
            MemoryEntry.deleted.is_(False),
        )
        .values(project_id=None)
    )
    await session.delete(project)
    await session.commit()
    await run_in_threadpool(
        remove_project_files,
        Path(request.app.state.settings.data_dir),
        material_ids,
        run_ids,
    )
    return Response(status_code=204)


@router.get("/projects/{project_id}/overview", summary="Get all project workspace data")
async def overview(project_id: str, session: SessionDep) -> dict:
    project = await require_entity(session, Project, project_id)
    result = {"project": serialize(project)}
    models = {
        "conversations": Conversation,
        "roadmaps": RoadmapVersion,
        "materials": Material,
        "exercises": Exercise,
        "proposals": Proposal,
        "tasks": Task,
        "memory_candidates": MemoryCandidate,
        "memory_entries": MemoryEntry,
        "runs": ExecutionRun,
        "learning_states": LearningState,
    }
    for key, model in models.items():
        if model is MemoryEntry:
            result[key] = [
                serialize(item) for item in await memory_service.confirmed_for_project(session, project_id)
            ]
            continue
        query = select(model).where(model.project_id == project_id).order_by(model.created_at)
        rows = await session.scalars(query)
        excluded = ("solution",) if model is Exercise else ()
        result[key] = [serialize(item, exclude=excluded) for item in rows]
    approvals = await session.scalars(
        select(Approval)
        .join(ExecutionRun, Approval.run_id == ExecutionRun.id)
        .where(ExecutionRun.project_id == project_id, Approval.status == "pending")
        .order_by(Approval.created_at)
    )
    result["approvals"] = [serialize(item) for item in approvals]
    return result


@router.post("/projects/{project_id}/conversations", status_code=201, summary="Create a conversation")
async def create_conversation(project_id: str, payload: ConversationCreate, session: SessionDep) -> dict:
    await require_entity(session, Project, project_id)
    context = await validate_conversation_context(session, project_id, payload.context)
    conversation = Conversation(project_id=project_id, **payload.model_dump(exclude={"context"}), context=context)
    session.add(conversation)
    await session.commit()
    return serialize(conversation)


@router.get("/conversations/{conversation_id}/messages", summary="List conversation messages")
async def list_messages(conversation_id: str, session: SessionDep) -> list[dict]:
    await require_entity(session, Conversation, conversation_id)
    messages = await session.scalars(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.created_at)
    )
    return [serialize(item) for item in messages]


@router.post(
    "/conversations/{conversation_id}/messages",
    status_code=201,
    summary="Send a message and queue a response",
)
async def send_message(conversation_id: str, payload: MessageCreate, session: SessionDep) -> dict:
    from src.runtime.queue import create_run

    conversation = await require_entity(session, Conversation, conversation_id)
    if not payload.content.strip():
        raise AppError("INVALID_INPUT", "Message content cannot be blank")
    message = Message(conversation_id=conversation_id, role="user", content=payload.content)
    session.add(message)
    await session.flush()
    run = await create_run(
        session,
        conversation.project_id,
        "chat",
        {"conversation_id": conversation_id, "message_id": message.id, "content": payload.content},
    )
    message.run_id = run.id
    await session.commit()
    return {"message": serialize(message), "run": serialize(run)}
