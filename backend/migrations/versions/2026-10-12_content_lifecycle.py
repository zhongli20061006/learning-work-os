"""Add the per-object lifecycle ledger for audited soft deletion."""

import sqlalchemy as sa
from alembic import op

revision = "20261012_0014_content_lifecycle"
down_revision = "20261012_0013_lifecycle_state"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "content_lifecycle",
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("content_id", sa.String(36), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("dependency_digest", sa.String(64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("deleted_at", sa.String(), nullable=True),
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("kind IN ('material','session','evidence','artifact')", name="ck_content_lifecycle_kind"),
        sa.CheckConstraint("state IN ('active','deleted','archived','redacted','revoked','withdrawn')", name="ck_content_lifecycle_state"),
        sa.CheckConstraint("revision >= 1", name="ck_content_lifecycle_revision"),
        sa.PrimaryKeyConstraint("id", name="pk_content_lifecycle"),
        sa.UniqueConstraint("kind", "content_id", name="uq_content_lifecycle_content"),
    )
    op.create_index("ix_content_lifecycle_content_id", "content_lifecycle", ["content_id"], unique=False)


def downgrade():
    raise RuntimeError("Content lifecycle history may contain user decisions; restore a consistent backup instead of downgrading.")
