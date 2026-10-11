from sqlalchemy import select

from src.errors import AppError
from src.identity.service import ensure_identity
from src.models import AgentDefinition


async def resolve_agent(session, role: str) -> AgentDefinition:
    await ensure_identity(session)
    agent = await session.scalar(
        select(AgentDefinition).where(AgentDefinition.role == role, AgentDefinition.status == "active")
        .order_by(AgentDefinition.version.desc())
    )
    if agent is None:
        raise AppError("AGENT_UNAVAILABLE", "The requested agent role is not available.", 503)
    return agent
