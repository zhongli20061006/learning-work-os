"""Bind conversations to an optional confirmed learning node."""

import sqlalchemy as sa
from alembic import op

revision = "20261009_0003"
down_revision = "20261008_0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "conversation",
        sa.Column("context", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
    )


def downgrade():
    with op.batch_alter_table("conversation") as batch:
        batch.drop_column("context")
