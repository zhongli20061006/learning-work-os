from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import select

from src.dependencies import SessionDep
from src.identity.service import ensure_identity
from src.models import AgentDefinition, Workspace
from src.projects.service import InputModel, Title
from src.serialization import serialize

router = APIRouter(tags=["identity"])


class ProfilePatch(InputModel):
    name: Title | None = Field(default=None, max_length=200)


@router.get("/profile")
async def profile(session: SessionDep):
    user, _ = await ensure_identity(session)
    await session.commit()
    return serialize(user)


@router.patch("/profile")
async def patch_profile(payload: ProfilePatch, session: SessionDep):
    user, _ = await ensure_identity(session)
    if payload.name is not None:
        user.name = payload.name
    await session.commit()
    return serialize(user)


@router.get("/workspaces")
async def workspaces(session: SessionDep):
    await ensure_identity(session)
    rows = await session.scalars(select(Workspace).order_by(Workspace.created_at))
    await session.commit()
    return [serialize(row) for row in rows]


@router.get("/agents")
async def agents(session: SessionDep):
    await ensure_identity(session)
    rows = await session.scalars(select(AgentDefinition).where(AgentDefinition.status == "active")
                                 .order_by(AgentDefinition.role, AgentDefinition.version.desc()))
    chosen = {}
    for row in rows:
        chosen.setdefault(row.role, {"id": row.id, "role": row.role, "version": row.version,
                                     "description": {"tutor": "学习与阅读导师", "coder": "代码执行助手",
                                                     "navigator": "只读下一步建议"}.get(row.role, row.role)})
    return list(chosen.values())
