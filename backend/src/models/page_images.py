"""Controlled page-image attachments sent explicitly to vision models (B8)."""

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, Entity


class MaterialPageImage(Entity, Base):
    """One user-confirmed page or image attachment bound to a material and Session."""

    __tablename__ = "material_page_image"
    project_id: Mapped[str] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), index=True)
    space_id: Mapped[str] = mapped_column(ForeignKey("space.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("session.id", ondelete="CASCADE"), index=True)
    material_id: Mapped[str] = mapped_column(ForeignKey("material.id", ondelete="CASCADE"), index=True)
    source_sha256: Mapped[str] = mapped_column(String(64))
    parse_result_id: Mapped[str | None] = mapped_column(
        ForeignKey("material_parse_result.id", ondelete="SET NULL"), nullable=True
    )
    source_kind: Mapped[str] = mapped_column(String(24))
    locator: Mapped[dict] = mapped_column(JSON, default=dict)
    image_relpath: Mapped[str] = mapped_column(Text)
    image_sha256: Mapped[str] = mapped_column(String(64))
    mime_type: Mapped[str] = mapped_column(String(32))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    byte_size: Mapped[int] = mapped_column(Integer)
    detail: Mapped[str] = mapped_column(String(16), default="high")
    pixel_provenance: Mapped[str] = mapped_column(String(32))
    request_id: Mapped[str] = mapped_column(String(100))
    message_id: Mapped[str | None] = mapped_column(
        ForeignKey("message.id", ondelete="SET NULL"), nullable=True, index=True
    )
    run_id: Mapped[str | None] = mapped_column(
        ForeignKey("execution_run.id", ondelete="SET NULL"), nullable=True, index=True
    )
    __table_args__ = (
        CheckConstraint("source_kind IN ('pdf_page','image_full','image_region')", name="source_kind"),
        CheckConstraint("mime_type IN ('image/png','image/jpeg','image/webp')", name="mime_type"),
        CheckConstraint("detail IN ('low','high','original','auto')", name="detail"),
        CheckConstraint(
            "pixel_provenance IN ('client_rendered_pdf_page','client_cropped_image','original_image_bytes')",
            name="pixel_provenance",
        ),
        CheckConstraint("length(source_sha256)=64", name="source_sha256"),
        CheckConstraint("length(image_sha256)=64", name="image_sha256"),
        CheckConstraint("width >= 1 AND height >= 1 AND byte_size >= 1", name="dimensions"),
        UniqueConstraint("session_id", "request_id", name="uq_page_image_session_request"),
        Index("ix_page_image_material_created", "material_id", "created_at"),
    )
