"""Accurate Learning identity; messages remain exclusively in Session."""

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity, ProjectEntity


class LearningActivity(ProjectEntity, Base):
    __tablename__ = "learning_activity"
    space_id: Mapped[str] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String)
    canonical_target: Mapped[dict] = mapped_column(JSON)
    activity_key: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    __table_args__ = (
        UniqueConstraint("space_id", "activity_key", name="uq_learning_activity_target"),
        CheckConstraint("kind IN ('node','practice','material','exploration')", name="kind"),
    )


class LearningActivityCurrent(Base):
    __tablename__ = "learning_activity_current"
    activity_id: Mapped[str] = mapped_column(ForeignKey("learning_activity.id", ondelete="CASCADE"), primary_key=True)
    current_session_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    revision: Mapped[int] = mapped_column(Integer)
    __table_args__ = (
        ForeignKeyConstraint(["current_session_id", "activity_id"], ["session.id", "session.learning_activity_id"],
                             name="fk_learning_activity_current_bound_session", ondelete="CASCADE"),
        CheckConstraint("revision >= 1", name="revision"),
    )


class LearningActivityRequest(Entity, Base):
    __tablename__ = "learning_activity_request"
    space_id: Mapped[str] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), index=True)
    operation: Mapped[str] = mapped_column(String, default="sessions")
    request_id: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    activity_id: Mapped[str] = mapped_column(ForeignKey("learning_activity.id", ondelete="CASCADE"))
    session_id: Mapped[str] = mapped_column(ForeignKey("session.id", ondelete="CASCADE"))
    __table_args__ = (UniqueConstraint("space_id", "operation", "request_id", name="uq_learning_activity_request"),)
