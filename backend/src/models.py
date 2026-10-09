from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def new_id():
    return str(uuid4())


def utcnow():
    return datetime.now(timezone.utc).isoformat()


class Base(DeclarativeBase):
    pass


class Entity:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    created_at: Mapped[str] = mapped_column(String, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String, default=utcnow, onupdate=utcnow)


class Project(Entity, Base):
    __tablename__ = "project"
    title: Mapped[str] = mapped_column(String(200))
    goal: Mapped[str] = mapped_column(Text, default="")
    stage: Mapped[str] = mapped_column(String, default="learning")
    active_roadmap_id: Mapped[str | None] = mapped_column(String, nullable=True)


class ProjectEntity(Entity):
    project_id: Mapped[str] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), index=True)


class Conversation(ProjectEntity, Base):
    __tablename__ = "conversation"
    title: Mapped[str] = mapped_column(String, default="新的对话")
    mode: Mapped[str] = mapped_column(String, default="learning")
    context: Mapped[dict] = mapped_column(JSON, default=dict, server_default=text("'{}'"))


class Message(Entity, Base):
    __tablename__ = "message"
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversation.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text)
    run_id: Mapped[str | None] = mapped_column(String, nullable=True)


class RoadmapVersion(ProjectEntity, Base):
    __tablename__ = "roadmap_version"
    title: Mapped[str] = mapped_column(String)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String, default="draft")
    nodes: Mapped[list] = mapped_column(JSON, default=list)
    source: Mapped[str] = mapped_column(String, default="manual")
    __table_args__ = (UniqueConstraint("project_id", "version"),)


class LearningState(ProjectEntity, Base):
    __tablename__ = "learning_state"
    node_id: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="not_started")
    notes: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (UniqueConstraint("project_id", "node_id"),)


class MemoryCandidate(ProjectEntity, Base):
    __tablename__ = "memory_candidate"
    layer: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text, default="user")
    status: Mapped[str] = mapped_column(String, default="pending")
    memory_entry_id: Mapped[str | None] = mapped_column(String, nullable=True)


class MemoryEntry(ProjectEntity, Base):
    __tablename__ = "memory_entry"
    project_id: Mapped[str | None] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), nullable=True, index=True
    )
    layer: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    candidate_id: Mapped[str] = mapped_column(String, unique=True)
    history: Mapped[list] = mapped_column(JSON, default=list)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)


class Material(ProjectEntity, Base):
    __tablename__ = "material"
    title: Mapped[str] = mapped_column(String)
    source_path: Mapped[str] = mapped_column(Text)
    snapshot_path: Mapped[str] = mapped_column(Text)
    manifest: Mapped[dict] = mapped_column(JSON, default=dict)
    analysis: Mapped[dict] = mapped_column(JSON, default=dict)


class Annotation(Entity, Base):
    __tablename__ = "annotation"
    material_id: Mapped[str] = mapped_column(ForeignKey("material.id", ondelete="CASCADE"), index=True)
    path: Mapped[str] = mapped_column(Text)
    start_line: Mapped[int] = mapped_column(Integer)
    end_line: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text)


class Exercise(ProjectEntity, Base):
    __tablename__ = "exercise"
    title: Mapped[str] = mapped_column(String)
    instructions: Mapped[str] = mapped_column(Text)
    starter_code: Mapped[str] = mapped_column(Text)
    solution: Mapped[str] = mapped_column(Text)
    test_code: Mapped[str] = mapped_column(Text)
    node_id: Mapped[str | None] = mapped_column(String, nullable=True)


class ExerciseAttempt(Entity, Base):
    __tablename__ = "exercise_attempt"
    exercise_id: Mapped[str] = mapped_column(ForeignKey("exercise.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(Text)
    run_id: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="queued")
    stdout: Mapped[str] = mapped_column(Text, default="")
    stderr: Mapped[str] = mapped_column(Text, default="")
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Proposal(ProjectEntity, Base):
    __tablename__ = "proposal"
    title: Mapped[str] = mapped_column(String)
    goal: Mapped[str] = mapped_column(Text)
    background: Mapped[str] = mapped_column(Text, default="")
    hypothesis: Mapped[str] = mapped_column(Text, default="")
    method: Mapped[str] = mapped_column(Text, default="")
    risks: Mapped[str] = mapped_column(Text, default="")
    acceptance_criteria: Mapped[str] = mapped_column(Text)
    material_id: Mapped[str | None] = mapped_column(ForeignKey("material.id"), nullable=True)
    status: Mapped[str] = mapped_column(String, default="draft")
    version: Mapped[int] = mapped_column(Integer, default=1)


class Task(ProjectEntity, Base):
    __tablename__ = "task"
    proposal_id: Mapped[str] = mapped_column(ForeignKey("proposal.id"), unique=True)
    title: Mapped[str] = mapped_column(String)
    instructions: Mapped[str] = mapped_column(Text)
    acceptance_criteria: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String, default="todo")


class ExecutionRun(ProjectEntity, Base):
    __tablename__ = "execution_run"
    kind: Mapped[str] = mapped_column(String)
    task_id: Mapped[str | None] = mapped_column(ForeignKey("task.id"), nullable=True)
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
        Index("uq_active_project_writer", "project_id", unique=True,
              sqlite_where=text("kind = 'coding' AND permission_level = 1 AND status IN ('queued', 'running', 'awaiting_approval', 'awaiting_review')")),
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


class Artifact(Entity, Base):
    __tablename__ = "artifact"
    run_id: Mapped[str] = mapped_column(ForeignKey("execution_run.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String)
    path: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text, default="")


class ProviderConfig(Entity, Base):
    __tablename__ = "provider_config"
    provider: Mapped[str] = mapped_column(String, unique=True, default="deepseek")
    model: Mapped[str] = mapped_column(String, default="deepseek-flash")
    daily_token_limit: Mapped[int] = mapped_column(Integer, default=1000000)
    run_token_limit: Mapped[int] = mapped_column(Integer, default=100000)
    max_output_tokens: Mapped[int] = mapped_column(Integer, default=4096)
    input_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    cached_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    output_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_date: Mapped[str | None] = mapped_column(String, nullable=True)


class PromptVersion(Entity, Base):
    __tablename__ = "prompt_version"
    purpose: Mapped[str] = mapped_column(String)
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("purpose", "version"),)


class UsageRecord(Entity, Base):
    __tablename__ = "usage_record"
    request_id: Mapped[str] = mapped_column(String, unique=True)
    project_id: Mapped[str] = mapped_column(String, index=True)
    run_id: Mapped[str] = mapped_column(String, index=True)
    purpose: Mapped[str] = mapped_column(String)
    model: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="reserved")
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cached_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    reserved_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_date: Mapped[str | None] = mapped_column(String, nullable=True)
    price_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    request_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    response_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    prompt_version_id: Mapped[str | None] = mapped_column(String, nullable=True)


class Budget(Entity, Base):
    __tablename__ = "budget"
    day: Mapped[str] = mapped_column(String, unique=True)
    used_tokens: Mapped[int] = mapped_column(Integer, default=0)
    reserved_tokens: Mapped[int] = mapped_column(Integer, default=0)


class RuntimeState(Base):
    __tablename__ = "runtime_state"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[str] = mapped_column(String, default=utcnow, onupdate=utcnow)
