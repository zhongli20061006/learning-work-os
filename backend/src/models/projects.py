from sqlalchemy import JSON, CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity, ProjectEntity


class Project(Entity, Base):
    __tablename__ = "project"
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspace.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    goal: Mapped[str] = mapped_column(Text, default="")
    stage: Mapped[str] = mapped_column(String, default="learning")
    status: Mapped[str] = mapped_column(String, default="active")
    lifecycle_state: Mapped[str] = mapped_column(String, default="active")
    lifecycle_revision: Mapped[int] = mapped_column(Integer, default=1)
    __table_args__ = (
        CheckConstraint("stage IN ('learning','exploration','prototype','work','completed')", name="stage"),
        CheckConstraint("status IN ('active','paused','completed')", name="status"),
        CheckConstraint("lifecycle_state IN ('active','archived','deleted_pending','deleted')", name="lifecycle_state"),
        CheckConstraint("lifecycle_revision >= 1", name="lifecycle_revision"),
    )


class Space(ProjectEntity, Base):
    __tablename__ = "space"
    name: Mapped[str] = mapped_column(String(200))
    preset: Mapped[str] = mapped_column(String, default="custom")
    capabilities: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String, default="active")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    lifecycle_state: Mapped[str] = mapped_column(String, default="active")
    lifecycle_revision: Mapped[int] = mapped_column(Integer, default=1)
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_space_project_name"),
        CheckConstraint("status IN ('active','archived')", name="status"),
        CheckConstraint("revision >= 1", name="revision"),
        CheckConstraint("lifecycle_state IN ('active','archived','deleted_pending','deleted')", name="lifecycle_state"),
        CheckConstraint("lifecycle_revision >= 1", name="lifecycle_revision"),
        CheckConstraint("json_valid(capabilities) AND json_type(capabilities) = 'array'", name="capabilities"),
    )


class SpaceMaterial(Entity, Base):
    __tablename__ = "space_material"
    space_id: Mapped[str] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), index=True)
    material_id: Mapped[str] = mapped_column(ForeignKey("material.id", ondelete="CASCADE"), index=True)
    __table_args__ = (UniqueConstraint("space_id", "material_id", name="uq_space_material_pair"),)


class SpaceArtifact(Entity, Base):
    __tablename__ = "space_artifact"
    space_id: Mapped[str] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), index=True)
    artifact_id: Mapped[str] = mapped_column(ForeignKey("artifact.id", ondelete="CASCADE"), index=True)
    __table_args__ = (UniqueConstraint("space_id", "artifact_id", name="uq_space_artifact_pair"),)


class DomainImportMap(Entity, Base):
    __tablename__ = "domain_import_map"
    source_table: Mapped[str] = mapped_column(String)
    source_key: Mapped[str] = mapped_column(Text)
    target_type: Mapped[str] = mapped_column(String)
    target_id: Mapped[str | None] = mapped_column(String, nullable=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), nullable=True, index=True)
    mapping_status: Mapped[str] = mapped_column(String, default="mapped")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("source_table", "source_key", "target_type", name="uq_domain_import_source_target"),)
