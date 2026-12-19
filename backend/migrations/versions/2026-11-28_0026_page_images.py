"""Add controlled page-image attachments and independent daily image budget (B8)."""

import sqlalchemy as sa
from alembic import op

revision = "20261128_0026_page_images"
down_revision = "20261127_0025_learning_handoff"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("provider_config") as batch:
        batch.add_column(
            sa.Column("daily_page_image_token_limit", sa.Integer(), nullable=False, server_default="1000000")
        )
        batch.add_column(
            sa.Column("daily_page_image_call_limit", sa.Integer(), nullable=False, server_default="300")
        )
    op.create_table(
        "page_image_budget",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("day", sa.String(), nullable=False, unique=True),
        sa.Column("used_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reserved_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("used_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reserved_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint(
            "used_tokens >= 0 AND reserved_tokens >= 0 AND used_calls >= 0 AND reserved_calls >= 0",
            name="ck_page_image_budget_non_negative",
        ),
    )
    op.create_table(
        "material_page_image",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("project_id", sa.String(), sa.ForeignKey("project.id", ondelete="CASCADE"), nullable=False),
        sa.Column("space_id", sa.String(), sa.ForeignKey("space.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_id", sa.String(), sa.ForeignKey("session.id", ondelete="CASCADE"), nullable=False),
        sa.Column("material_id", sa.String(), sa.ForeignKey("material.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column(
            "parse_result_id",
            sa.String(),
            sa.ForeignKey("material_parse_result.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("source_kind", sa.String(24), nullable=False),
        sa.Column("locator", sa.JSON(), nullable=False),
        sa.Column("image_relpath", sa.Text(), nullable=False),
        sa.Column("image_sha256", sa.String(64), nullable=False),
        sa.Column("mime_type", sa.String(32), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("detail", sa.String(16), nullable=False, server_default="high"),
        sa.Column("pixel_provenance", sa.String(32), nullable=False),
        sa.Column("request_id", sa.String(100), nullable=False),
        sa.Column("message_id", sa.String(), sa.ForeignKey("message.id", ondelete="SET NULL"), nullable=True),
        sa.Column("run_id", sa.String(), sa.ForeignKey("execution_run.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("source_kind IN ('pdf_page','image_full','image_region')", name="ck_material_page_image_source_kind"),
        sa.CheckConstraint("mime_type IN ('image/png','image/jpeg','image/webp')", name="ck_material_page_image_mime_type"),
        sa.CheckConstraint("detail IN ('low','high','original','auto')", name="ck_material_page_image_detail"),
        sa.CheckConstraint(
            "pixel_provenance IN ('client_rendered_pdf_page','client_cropped_image','original_image_bytes')",
            name="ck_material_page_image_pixel_provenance",
        ),
        sa.CheckConstraint("length(source_sha256)=64", name="ck_material_page_image_source_sha256"),
        sa.CheckConstraint("length(image_sha256)=64", name="ck_material_page_image_image_sha256"),
        sa.CheckConstraint("width >= 1 AND height >= 1 AND byte_size >= 1", name="ck_material_page_image_dimensions"),
        sa.UniqueConstraint("session_id", "request_id", name="uq_page_image_session_request"),
    )
    op.create_index("ix_material_page_image_project_id", "material_page_image", ["project_id"])
    op.create_index("ix_material_page_image_space_id", "material_page_image", ["space_id"])
    op.create_index("ix_material_page_image_session_id", "material_page_image", ["session_id"])
    op.create_index("ix_material_page_image_material_id", "material_page_image", ["material_id"])
    op.create_index("ix_material_page_image_message_id", "material_page_image", ["message_id"])
    op.create_index("ix_material_page_image_run_id", "material_page_image", ["run_id"])
    op.create_index("ix_page_image_material_created", "material_page_image", ["material_id", "created_at"])


def downgrade():
    db = op.get_bind()
    has_images = db.execute(sa.text("SELECT 1 FROM material_page_image LIMIT 1")).scalar()
    has_usage = db.execute(
        sa.text("SELECT 1 FROM usage_record WHERE purpose = 'chat_page_image' LIMIT 1")
    ).scalar()
    has_budget = db.execute(
        sa.text(
            "SELECT 1 FROM page_image_budget WHERE used_tokens != 0 "
            "OR reserved_tokens != 0 OR used_calls != 0 OR reserved_calls != 0 LIMIT 1"
        )
    ).scalar()
    has_custom_limits = db.execute(sa.text(
        "SELECT 1 FROM provider_config WHERE daily_page_image_token_limit != 1000000 "
        "OR daily_page_image_call_limit != 300 LIMIT 1"
    )).scalar()
    if has_images or has_usage or has_budget or has_custom_limits:
        raise RuntimeError(
            "PAGE_IMAGE_DOWNGRADE_LOSS: preserve page image attachments, provider usage and custom limits before downgrade."
        )
    op.drop_table("material_page_image")
    op.drop_table("page_image_budget")
    with op.batch_alter_table("provider_config") as batch:
        batch.drop_column("daily_page_image_call_limit")
        batch.drop_column("daily_page_image_token_limit")
