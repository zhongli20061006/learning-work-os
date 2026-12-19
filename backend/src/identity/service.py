import json
from uuid import UUID, uuid5

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from src.models import AgentDefinition, LocalUser, Workspace

_NAMESPACE = UUID("4aec2338-b65a-50ab-9234-35d8957a7783")


def _stable_id(*parts) -> str:
    key = json.dumps(list(parts), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return str(uuid5(_NAMESPACE, key))


def default_workspace_id() -> str:
    """Return the stable local workspace id without creating identity records."""
    return _stable_id("workspace", "default")


async def get_default_workspace(session):
    """Read the existing local workspace without turning a GET into a write."""
    return await session.get(Workspace, default_workspace_id())


async def ensure_identity(session):
    user_id = _stable_id("local_user", "default")
    user = await session.get(LocalUser, user_id)
    if user is None:
        await session.execute(insert(LocalUser).values(id=user_id, name="本地用户")
                              .on_conflict_do_nothing(index_elements=[LocalUser.id]))
        user = await session.get(LocalUser, user_id)
    workspace_id = default_workspace_id()
    workspace = await session.get(Workspace, workspace_id)
    if workspace is None:
        await session.execute(insert(Workspace).values(id=workspace_id, owner_user_id=user_id, name="个人工作区")
                              .on_conflict_do_nothing(index_elements=[Workspace.id]))
        workspace = await session.get(Workspace, workspace_id)
    roles = {
        "tutor": ["chat", "hint", "explain", "proposal", "graph_generate", "mastery_assess"],
        "coder": ["coding"],
        "navigator": ["navigator"],
    }
    for role, purposes in roles.items():
        agent = await session.scalar(select(AgentDefinition).where(AgentDefinition.role == role, AgentDefinition.version == 1))
        if agent is None:
            await session.execute(insert(AgentDefinition).values(
                id=_stable_id("agent_definition", role, 1), role=role, version=1,
                context_policy={"exclude": ["solutions", "test_source", "candidate_memory"]},
                tool_policy={"native_execution": role == "coder", "user_initiated": True},
                prompt_purposes=purposes, status="active",
            ).on_conflict_do_nothing(index_elements=[AgentDefinition.role, AgentDefinition.version]))
        elif not agent.prompt_purposes:
            agent.prompt_purposes = purposes
    await session.flush()
    return user, workspace
