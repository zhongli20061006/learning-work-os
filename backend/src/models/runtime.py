from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity, ProjectEntity, utcnow


class ExecutionRun(ProjectEntity, Base):
    __tablename__ = "execution_run"
    kind: Mapped[str] = mapped_column(String)
    task_id: Mapped[str | None] = mapped_column(ForeignKey("task.id"), nullable=True)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("session.id", ondelete="SET NULL"), nullable=True, index=True)
    context_snapshot_id: Mapped[str | None] = mapped_column(ForeignKey("context_snapshot.id", ondelete="SET NULL"), nullable=True)
    agent_definition_id: Mapped[str | None] = mapped_column(ForeignKey("agent_definition.id"), nullable=True)
    status: Mapped[str] = mapped_column(String, default="queued", index=True)
    input_data: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    permission_level: Mapped[int] = mapped_column(Integer, default=0)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    workspace_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    codex_thread_id: Mapped[str | None] = mapped_column(String, nullable=True)
    worker_id: Mapped[str | None] = mapped_column(String, nullable=True)
    __table_args__ = (
        Index("uq_active_project_writer", "project_id", unique=True, sqlite_where=text("kind = 'coding' AND permission_level = 1 AND status IN ('queued', 'running', 'awaiting_approval', 'awaiting_review')")),
        Index("uq_active_session_chat", "session_id", unique=True, sqlite_where=text("kind IN ('chat','practice_assist') AND session_id IS NOT NULL AND status IN ('queued', 'running', 'awaiting_approval', 'awaiting_review')")),
    )


class RunEvent(Entity, Base):
    __tablename__ = "run_event"
    run_id: Mapped[str] = mapped_column(ForeignKey("execution_run.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(String)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("run_id", "seq"),)


class Approval(Entity, Base):
    __tablename__ = "approval"
    run_id: Mapped[str] = mapped_column(ForeignKey("execution_run.id", ondelete="CASCADE"), index=True)
    request_id: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String, default="pending")
    decision: Mapped[str | None] = mapped_column(String, nullable=True)


class RuntimeState(Base):
    __tablename__ = "runtime_state"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[str] = mapped_column(String, default=utcnow, onupdate=utcnow)
