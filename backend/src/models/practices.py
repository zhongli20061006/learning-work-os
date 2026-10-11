from sqlalchemy import JSON, CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity, ProjectEntity


class Practice(ProjectEntity, Base):
    __tablename__ = "practice"
    space_id: Mapped[str] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), index=True)
    node_id: Mapped[str | None] = mapped_column(ForeignKey("learning_node.id", ondelete="SET NULL"), nullable=True, index=True)
    node_revision_id: Mapped[str | None] = mapped_column(ForeignKey("learning_node_revision.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    instructions: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(String, default="coding")
    difficulty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String, default="manual")
    source_run_id: Mapped[str | None] = mapped_column(ForeignKey("execution_run.id", ondelete="SET NULL"), nullable=True)
    __table_args__ = (
        CheckConstraint("type IN ('coding','quiz','writing','speaking','experiment')", name="type"),
        CheckConstraint("difficulty IS NULL OR difficulty BETWEEN 1 AND 5", name="difficulty"),
    )


class PracticeCodingConfig(Base):
    __tablename__ = "practice_coding_config"
    practice_id: Mapped[str] = mapped_column(ForeignKey("practice.id", ondelete="CASCADE"), primary_key=True)
    language: Mapped[str] = mapped_column(String, default="python")
    runner: Mapped[str] = mapped_column(String, default="python-unittest")
    starter_code: Mapped[str] = mapped_column(Text, default="")
    solution: Mapped[str] = mapped_column(Text, default="")
    test_code: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (
        CheckConstraint("language='python'", name="language"),
        CheckConstraint("runner='python-unittest'", name="runner"),
    )


class PracticeAttempt(Entity, Base):
    __tablename__ = "practice_attempt"
    practice_id: Mapped[str] = mapped_column(ForeignKey("practice.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("session.id", ondelete="SET NULL"), nullable=True)
    context_snapshot_id: Mapped[str | None] = mapped_column(ForeignKey("context_snapshot.id", ondelete="SET NULL"), nullable=True)
    submission: Mapped[dict] = mapped_column(JSON, default=dict)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("execution_run.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String, default="queued")
    stdout: Mapped[str] = mapped_column(Text, default="")
    stderr: Mapped[str] = mapped_column(Text, default="")
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
