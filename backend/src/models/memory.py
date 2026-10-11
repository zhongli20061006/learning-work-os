from sqlalchemy import JSON, Boolean, CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, ProjectEntity


class MemoryCandidate(ProjectEntity, Base):
    __tablename__ = "memory_candidate"
    user_id: Mapped[str | None] = mapped_column(ForeignKey("local_user.id"), nullable=True)
    workspace_id: Mapped[str | None] = mapped_column(ForeignKey("workspace.id"), nullable=True)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("session.id", ondelete="SET NULL"), nullable=True)
    node_id: Mapped[str | None] = mapped_column(ForeignKey("learning_node.id", ondelete="SET NULL"), nullable=True)
    layer: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text, default="user")
    origin: Mapped[dict] = mapped_column(JSON, default=dict)
    confidence: Mapped[float | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(String, default="pending")
    memory_entry_id: Mapped[str | None] = mapped_column(String, nullable=True)
    __table_args__ = (
        CheckConstraint("layer IN ('personal','project','session','learning')", name="layer"),
        CheckConstraint("status IN ('pending','confirmed','rejected')", name="status"),
    )


class MemoryEntry(ProjectEntity, Base):
    __tablename__ = "memory_entry"
    project_id: Mapped[str | None] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("local_user.id"), nullable=True)
    workspace_id: Mapped[str | None] = mapped_column(ForeignKey("workspace.id"), nullable=True)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("session.id", ondelete="SET NULL"), nullable=True)
    node_id: Mapped[str | None] = mapped_column(ForeignKey("learning_node.id", ondelete="SET NULL"), nullable=True)
    layer: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    origin: Mapped[dict] = mapped_column(JSON, default=dict)
    confidence: Mapped[float | None] = mapped_column(nullable=True)
    candidate_id: Mapped[str] = mapped_column(String, unique=True)
    history: Mapped[list] = mapped_column(JSON, default=list)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String, default="confirmed")
    __table_args__ = (
        CheckConstraint("layer IN ('personal','project','session','learning')", name="layer"),
        CheckConstraint("status IN ('confirmed','expired')", name="status"),
    )
