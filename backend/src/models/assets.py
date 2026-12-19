from sqlalchemy import JSON, CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity, ProjectEntity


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


class Artifact(ProjectEntity, Base):
    __tablename__ = "artifact"
    origin_space_id: Mapped[str | None] = mapped_column(ForeignKey("space.id", ondelete="SET NULL"), nullable=True)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("session.id", ondelete="SET NULL"), nullable=True)
    task_id: Mapped[str | None] = mapped_column(ForeignKey("task.id", ondelete="SET NULL"), nullable=True, index=True)
    node_id: Mapped[str | None] = mapped_column(ForeignKey("learning_node.id", ondelete="SET NULL"), nullable=True)
    source_run_id: Mapped[str | None] = mapped_column(ForeignKey("execution_run.id", ondelete="SET NULL"), nullable=True, index=True)
    creator_kind: Mapped[str] = mapped_column(String, default="agent")
    creator_user_id: Mapped[str | None] = mapped_column(ForeignKey("local_user.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(String(200), default="成果")
    status: Mapped[str] = mapped_column(String, default="draft")
    visibility: Mapped[str] = mapped_column(String, default="run_only")
    current_version_id: Mapped[str | None] = mapped_column(ForeignKey("artifact_version.id", use_alter=True), nullable=True)
    __table_args__ = (
        CheckConstraint("status IN ('draft','accepted')", name="status"),
        CheckConstraint("visibility IN ('run_only','project')", name="visibility"),
        CheckConstraint("creator_kind IN ('user','agent','legacy')", name="creator_kind"),
    )


class ArtifactVersion(Entity, Base):
    __tablename__ = "artifact_version"
    artifact_id: Mapped[str] = mapped_column(ForeignKey("artifact.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_relpath: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str] = mapped_column(String)
    source_run_id: Mapped[str | None] = mapped_column(ForeignKey("execution_run.id", ondelete="SET NULL"), nullable=True)
    __table_args__ = (
        UniqueConstraint("artifact_id", "version", name="uq_artifact_version_number"),
        CheckConstraint("version >= 1", name="version"),
    )
