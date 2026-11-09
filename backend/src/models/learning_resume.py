"""One resume position per Space; all source bodies stay with their existing owners."""
from sqlalchemy import JSON, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity, utcnow


class LearningResumeState(Base):
    __tablename__ = "learning_resume_state"
    space_id: Mapped[str] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"))
    target: Mapped[dict] = mapped_column(JSON)
    locator: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    node_target: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    sessions: Mapped[dict] = mapped_column(JSON, default=dict)
    revision: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[str] = mapped_column(String, default=utcnow, onupdate=utcnow)
    __table_args__ = (CheckConstraint("revision >= 1", name="revision"),)


class LearningResumeRequest(Entity, Base):
    __tablename__ = "learning_resume_request"
    space_id: Mapped[str] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), index=True)
    request_id: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    result_revision: Mapped[int] = mapped_column(Integer)
    __table_args__ = (UniqueConstraint("space_id", "request_id", name="uq_learning_resume_request"),
                     CheckConstraint("result_revision >= 1", name="result_revision"))
