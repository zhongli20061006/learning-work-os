"""Version frozen memory so edits and revocations invalidate queued context."""

import sqlalchemy as sa
from alembic import op

revision = "20261101_0019_memory_revision"
down_revision = "20261025_0018_material_library"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("memory_entry", sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))


def downgrade():
    op.drop_column("memory_entry", "revision")
