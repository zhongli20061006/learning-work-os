"""Uploaded material provenance, immutable parse results and node links."""

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity, utcnow


class MaterialDocument(Base):
    """One uploaded source identity; bytes remain under the existing material directory."""

    __tablename__ = "material_document"
    material_id: Mapped[str] = mapped_column(
        ForeignKey("material.id", ondelete="CASCADE"), primary_key=True
    )
    source_kind: Mapped[str] = mapped_column(String(24))
    media_kind: Mapped[str] = mapped_column(String(16))
    original_relpath: Mapped[str] = mapped_column(Text)
    source_sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    mime_type: Mapped[str] = mapped_column(String(200))
    parse_status: Mapped[str] = mapped_column(String(20), default="not_requested")
    current_parse_result_id: Mapped[str | None] = mapped_column(
        ForeignKey("material_parse_result.id", ondelete="SET NULL", use_alter=True), nullable=True
    )
    revision: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[str] = mapped_column(String, default=utcnow)
    updated_at: Mapped[str] = mapped_column(String, default=utcnow, onupdate=utcnow)
    __table_args__ = (
        CheckConstraint(
            "source_kind IN ('uploaded_file','uploaded_directory','legacy_snapshot')",
            name="source_kind",
        ),
        CheckConstraint(
            "media_kind IN ('text','code','directory','pdf','docx','pptx','xlsx','image')",
            name="media_kind",
        ),
        CheckConstraint(
            "parse_status IN ('not_requested','queued','running','ready','partial','failed','unsupported','cancelled')",
            name="parse_status",
        ),
        CheckConstraint("length(source_sha256)=64", name="source_sha256"),
        CheckConstraint("size_bytes >= 0", name="size_bytes"),
        CheckConstraint("revision >= 1", name="revision"),
    )


class MaterialParseResult(Entity, Base):
    """Immutable terminal observation for one queued parse run."""

    __tablename__ = "material_parse_result"
    material_id: Mapped[str] = mapped_column(
        ForeignKey("material.id", ondelete="CASCADE"), index=True
    )
    source_sha256: Mapped[str] = mapped_column(String(64))
    parser_name: Mapped[str] = mapped_column(String(80))
    parser_version: Mapped[str] = mapped_column(String(40))
    schema_version: Mapped[int] = mapped_column(Integer, default=1)
    result_relpath: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20))
    diagnostics: Mapped[dict] = mapped_column(JSON, default=dict)
    source_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("execution_run.id", ondelete="SET NULL"), nullable=True, index=True
    )
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','running','ready','partial','failed','unsupported','cancelled')",
            name="status",
        ),
        CheckConstraint("length(source_sha256)=64", name="source_sha256"),
        CheckConstraint("schema_version=1", name="schema_version"),
        UniqueConstraint("material_id", "source_run_id", name="uq_material_parse_run"),
        Index("ix_material_parse_material_created", "material_id", "created_at"),
    )


class MaterialRequest(Entity, Base):
    """Idempotency receipt for one Space-scoped material mutation."""

    __tablename__ = "material_request"
    space_id: Mapped[str] = mapped_column(
        ForeignKey("space.id", ondelete="CASCADE"), index=True
    )
    operation: Mapped[str] = mapped_column(String(16))
    request_id: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    result_refs: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (
        CheckConstraint("operation IN ('upload','parse','link','unlink')", name="operation"),
        CheckConstraint("length(request_hash)=64", name="request_hash"),
        UniqueConstraint("space_id", "operation", "request_id", name="uq_material_request"),
    )


class LearningNodeMaterial(Entity, Base):
    """A durable many-to-many reference; unlink removes only this row."""

    __tablename__ = "learning_node_material"
    node_id: Mapped[str] = mapped_column(
        ForeignKey("learning_node.id", ondelete="CASCADE"), index=True
    )
    material_id: Mapped[str] = mapped_column(
        ForeignKey("material.id", ondelete="CASCADE"), index=True
    )
    revision: Mapped[int] = mapped_column(Integer, default=1)
    created_in_space_id: Mapped[str] = mapped_column(
        ForeignKey("space.id", ondelete="CASCADE"), index=True
    )
    created_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("local_user.id", ondelete="SET NULL"), nullable=True
    )
    __table_args__ = (
        UniqueConstraint("node_id", "material_id", name="uq_learning_node_material_pair"),
        CheckConstraint("revision >= 1", name="revision"),
    )
