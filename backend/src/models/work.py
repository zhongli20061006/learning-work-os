from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity, ProjectEntity


class Proposal(ProjectEntity, Base):
    __tablename__ = "proposal"
    space_id: Mapped[str] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), index=True)
    delivery_space_id: Mapped[str | None] = mapped_column(ForeignKey("space.id"), nullable=True)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("session.id", ondelete="SET NULL"), nullable=True)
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
    __table_args__ = (CheckConstraint("status IN ('draft','confirmed','rejected')", name="status"),)


class Task(ProjectEntity, Base):
    __tablename__ = "task"
    project_id: Mapped[str | None] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), index=True, nullable=True)
    space_id: Mapped[str | None] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), index=True, nullable=True)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("session.id", ondelete="SET NULL"), nullable=True)
    proposal_id: Mapped[str | None] = mapped_column(ForeignKey("proposal.id"), unique=True, nullable=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspace.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    creation_kind: Mapped[str] = mapped_column(String(20))
    origin: Mapped[str] = mapped_column(String(20), default="unknown")
    title: Mapped[str] = mapped_column(String)
    instructions: Mapped[str] = mapped_column(Text)
    acceptance_criteria: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String, default="planned")
    __table_args__ = (
        CheckConstraint("revision >= 1", name="revision"),
        CheckConstraint("origin IN ('work','proposal','unknown')", name="origin"),
        CheckConstraint(
            "(creation_kind = 'manual' AND project_id IS NULL AND space_id IS NULL "
            "AND proposal_id IS NULL AND session_id IS NULL AND status IN ('planned','in_progress','completed') "
            "AND origin IN ('work','unknown')) OR "
            "(creation_kind = 'proposal' AND project_id IS NOT NULL AND space_id IS NOT NULL "
            "AND proposal_id IS NOT NULL AND status IN ('planned','running','waiting_review','completed') "
            "AND origin IN ('proposal','unknown'))", name="mode",
        ),
        CheckConstraint("creation_kind != 'manual' OR (length(title) BETWEEN 1 AND 200 "
                        "AND length(trim(title)) >= 1 AND length(instructions) <= 100000 "
                        "AND length(acceptance_criteria) <= 100000)", name="manual_content"),
    )


class TaskAssociation(Entity, Base):
    __tablename__ = "task_association"
    task_id: Mapped[str] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), nullable=True, index=True)
    space_id: Mapped[str | None] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), nullable=True, index=True)
    __table_args__ = (
        CheckConstraint(
            "(project_id IS NOT NULL AND space_id IS NULL) OR "
            "(project_id IS NULL AND space_id IS NOT NULL)",
            name="target",
        ),
        UniqueConstraint("task_id", "project_id", name="uq_task_association_task_project"),
        UniqueConstraint("task_id", "space_id", name="uq_task_association_task_space"),
    )


def manual_task_scope():
    """Single owner of the independent-Work invariant: manual Tasks stay org-free."""
    return (
        Task.creation_kind == "manual",
        Task.project_id.is_(None),
        Task.space_id.is_(None),
        Task.proposal_id.is_(None),
        Task.session_id.is_(None),
    )
