from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity


class LocalUser(Entity, Base):
    __tablename__ = "local_user"
    name: Mapped[str] = mapped_column(String(200), default="本地用户")


class Workspace(Entity, Base):
    __tablename__ = "workspace"
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("local_user.id"), index=True)
    name: Mapped[str] = mapped_column(String(200), default="个人工作区")
