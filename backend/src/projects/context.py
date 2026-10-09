"""Validate immutable lesson bindings and assemble untrusted chat context."""

from typing import Literal

from pydantic import ConfigDict, Field, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.errors import AppError
from src.models import Conversation, Exercise, LearningState, Project, RoadmapVersion
from src.projects.service import InputModel
from src.serialization import serialize


class ProjectContext(InputModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class LearningNodeContext(ProjectContext):
    kind: Literal["learning_node"]
    roadmap_id: str = Field(min_length=1, max_length=36)
    node_id: str = Field(min_length=1, max_length=200)


ConversationContext = ProjectContext | LearningNodeContext
CONTEXT_ADAPTER = TypeAdapter(ConversationContext)


async def require_learning_node(
    session: AsyncSession, project_id: str, context: LearningNodeContext
) -> tuple[RoadmapVersion, dict]:
    """Resolve the exact confirmed version, including an older confirmed lesson."""
    roadmap = await session.get(RoadmapVersion, context.roadmap_id)
    if roadmap is None or roadmap.project_id != project_id:
        raise AppError("CONTEXT_ROADMAP_NOT_FOUND", "The learning roadmap does not belong to this project.", 404)
    if roadmap.status != "confirmed":
        raise AppError("CONTEXT_ROADMAP_UNCONFIRMED", "Confirm the roadmap before starting a lesson chat.", 409)
    nodes = [
        node for node in roadmap.nodes
        if isinstance(node, dict) and node.get("id") == context.node_id
    ]
    if len(nodes) != 1:
        raise AppError("CONTEXT_NODE_NOT_FOUND", "The exact learning node is unavailable in this roadmap.", 404)
    return roadmap, nodes[0]


async def validate_conversation_context(
    session: AsyncSession, project_id: str, context: ConversationContext
) -> dict:
    """Return only the canonical binding; never store supplied lesson metadata."""
    if isinstance(context, LearningNodeContext):
        await require_learning_node(session, project_id, context)
    return context.model_dump()


def node_summary(node: dict) -> dict:
    return {key: node.get(key, "") for key in ("id", "title", "description")}


def roadmap_summary(roadmap: RoadmapVersion, *, include_nodes: bool = False) -> dict:
    result = {key: getattr(roadmap, key) for key in ("id", "title", "version", "status")}
    if include_nodes:
        result["nodes"] = [node_summary(node) for node in roadmap.nodes if isinstance(node, dict)]
    return result


async def assemble_chat_context(
    session: AsyncSession, project: Project, conversation: Conversation
) -> dict:
    """Expose saved facts for one binding, excluding reference answers and tests."""
    try:
        binding = CONTEXT_ADAPTER.validate_python(conversation.context)
    except ValidationError as exc:
        raise AppError("context_unavailable", "The conversation's saved context is invalid.", 409) from exc

    active = None
    if project.active_roadmap_id:
        active = await session.get(RoadmapVersion, project.active_roadmap_id)
        if active is None or active.project_id != project.id or active.status != "confirmed":
            raise AppError("context_unavailable", "The project's active confirmed roadmap is unavailable.", 409)

    context = {
        "mode": conversation.mode,
        "binding": binding.model_dump(),
        "active_roadmap": roadmap_summary(active, include_nodes=True) if active else None,
        "bound_roadmap": None,
        "learning_node": None,
        "learning_state": None,
        "exercises": [],
    }
    if isinstance(binding, LearningNodeContext):
        try:
            roadmap, node = await require_learning_node(session, project.id, binding)
        except AppError as exc:
            raise AppError("context_unavailable", "The conversation's bound learning node is unavailable.", 409) from exc
        state = await session.scalar(
            select(LearningState).where(
                LearningState.project_id == project.id,
                LearningState.node_id == binding.node_id,
            )
        )
        exercises = await session.execute(
            select(
                Exercise.id, Exercise.title, Exercise.instructions, Exercise.starter_code, Exercise.node_id
            )
            .where(Exercise.project_id == project.id, Exercise.node_id == binding.node_id)
            .order_by(Exercise.created_at, Exercise.id)
        )
        context.update(
            bound_roadmap=roadmap_summary(roadmap),
            learning_node=node_summary(node),
            learning_state=serialize(state) if state else None,
            exercises=[dict(exercise) for exercise in exercises.mappings()],
        )
    return context
