"""Allow personal memory to survive removal of its source project."""

import sqlalchemy as sa
from alembic import op

revision = "20261008_0002"
down_revision = "20261008_0001"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("memory_entry") as batch:
        batch.alter_column("project_id", existing_type=sa.String(length=36), nullable=True)


def downgrade():
    orphaned = op.get_bind().execute(
        sa.text("SELECT COUNT(*) FROM memory_entry WHERE project_id IS NULL")
    ).scalar_one()
    if orphaned:
        raise RuntimeError("Reassign personal memories to a project before downgrading; no memories were deleted.")
    with op.batch_alter_table("memory_entry") as batch:
        batch.alter_column("project_id", existing_type=sa.String(length=36), nullable=False)
