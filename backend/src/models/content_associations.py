"""Additive associations and persistent deletion safety markers; no ownership changes."""

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity


class AssociationTarget:
    project_id: Mapped[str | None] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), nullable=True, index=True)
    space_id: Mapped[str | None] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), nullable=True, index=True)


def constraints(table, owner):
    return (
        CheckConstraint("(project_id IS NOT NULL AND space_id IS NULL) OR (project_id IS NULL AND space_id IS NOT NULL)", name="target"),
        UniqueConstraint(owner, "project_id", name=f"uq_{table}_owner_project"),
        UniqueConstraint(owner, "space_id", name=f"uq_{table}_owner_space"),
    )


class MaterialAssociation(Entity, AssociationTarget, Base):
    __tablename__ = "material_association"
    material_id: Mapped[str] = mapped_column(ForeignKey("material.id", ondelete="CASCADE"), index=True)
    __table_args__ = constraints(__tablename__, "material_id")


class SessionAssociation(Entity, AssociationTarget, Base):
    __tablename__ = "session_association"
    session_id: Mapped[str] = mapped_column(ForeignKey("session.id", ondelete="CASCADE"), index=True)
    __table_args__ = constraints(__tablename__, "session_id")


class AssessmentAssociation(Entity, AssociationTarget, Base):
    __tablename__ = "assessment_association"
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessment.id", ondelete="CASCADE"), index=True)
    __table_args__ = constraints(__tablename__, "assessment_id")


class ArtifactAssociation(Entity, AssociationTarget, Base):
    __tablename__ = "artifact_association"
    artifact_id: Mapped[str] = mapped_column(ForeignKey("artifact.id", ondelete="CASCADE"), index=True)
    __table_args__ = constraints(__tablename__, "artifact_id")


class ContentRetention(Entity, Base):
    """Never grants access. Prevents cascading deletion until S5 resolves lifecycles."""

    __tablename__ = "content_retention"
    kind: Mapped[str] = mapped_column(String(16))
    content_id: Mapped[str] = mapped_column(String(36), index=True)
    source_project_id: Mapped[str] = mapped_column(ForeignKey("project.id", ondelete="RESTRICT"), index=True)
    __table_args__ = (
        CheckConstraint("kind IN ('material','session','evidence','artifact','graph')", name="kind"),
        UniqueConstraint("kind", "content_id", "source_project_id", name="uq_content_retention_source"),
    )


class ContentLifecycle(Entity, Base):
    """Per-object lifecycle ledger; state semantics are defined by content kind."""

    __tablename__ = "content_lifecycle"
    kind: Mapped[str] = mapped_column(String(16))
    content_id: Mapped[str] = mapped_column(String(36), index=True)
    state: Mapped[str] = mapped_column(String(16))
    revision: Mapped[int] = mapped_column(Integer, default=1)
    dependency_digest: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(Text, default="")
    deleted_at: Mapped[str | None] = mapped_column(String, nullable=True)
    __table_args__ = (
        CheckConstraint("kind IN ('material','session','evidence','artifact')", name="kind"),
        CheckConstraint("state IN ('active','deleted','archived','redacted','revoked','withdrawn')", name="state"),
        CheckConstraint("revision >= 1", name="revision"),
        UniqueConstraint("kind", "content_id", name="uq_content_lifecycle_content"),
    )
