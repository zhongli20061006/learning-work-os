from sqlalchemy import JSON, Boolean, CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity, ProjectEntity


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
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    context_space_id: Mapped[str | None] = mapped_column(ForeignKey("space.id"), nullable=True)
    source_refs: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    __table_args__ = (
        CheckConstraint("layer IN ('personal','project','session','learning')", name="layer"),
        CheckConstraint("status IN ('pending','confirmed','rejected')", name="status"),
        CheckConstraint("revision >= 1", name="revision"),
        CheckConstraint("context_space_id IS NULL OR layer = 'project'", name="context_space_layer"),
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
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    context_space_id: Mapped[str | None] = mapped_column(ForeignKey("space.id"), nullable=True)
    source_refs: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    content_sha256: Mapped[str] = mapped_column(String(64), default="", server_default="")
    revoked_at: Mapped[str | None] = mapped_column(String, nullable=True)
    revoked_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    index_dirty: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    index_generation: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    __table_args__ = (
        CheckConstraint("layer IN ('personal','project','session','learning')", name="layer"),
        CheckConstraint("status IN ('confirmed','expired','revoked')", name="status"),
        CheckConstraint("revision >= 1", name="revision"),
        CheckConstraint("index_generation >= 0", name="index_generation"),
        CheckConstraint("context_space_id IS NULL OR layer = 'project'", name="context_space_layer"),
    )


class MemoryAuditEvent(Entity, Base):
    __tablename__ = "memory_audit_event"
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspace.id"))
    actor_user_id: Mapped[str] = mapped_column(ForeignKey("local_user.id"))
    project_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    candidate_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    memory_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    operation: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(30))
    request_id: Mapped[str] = mapped_column(String(100))
    from_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    to_revision: Mapped[int] = mapped_column(Integer)
    content_sha256: Mapped[str] = mapped_column(String(64))
    scope: Mapped[dict] = mapped_column(JSON, default=dict)
    source_refs: Mapped[list] = mapped_column(JSON, default=list)
    reason: Mapped[str | None] = mapped_column(String, nullable=True)
    __table_args__ = (UniqueConstraint("workspace_id", "operation", "request_id", "action",
                                      name="uq_memory_audit_operation_action"),)


class MemoryOperationRequest(Entity, Base):
    __tablename__ = "memory_operation_request"
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspace.id"))
    operation: Mapped[str] = mapped_column(String(50))
    request_id: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    result_refs: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("workspace_id", "operation", "request_id",
                                      name="uq_memory_operation_request"),)
