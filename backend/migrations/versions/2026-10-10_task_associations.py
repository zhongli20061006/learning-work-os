"""Add associations from independent manual Work items to Projects and Spaces."""

import sqlalchemy as sa
from alembic import op

revision = "20261010_0010_task_associations"
down_revision = "20261010_0009_learning_associations"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "task_association",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("space_id", sa.String(length=36), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint(
            "(project_id IS NOT NULL AND space_id IS NULL) OR "
            "(project_id IS NULL AND space_id IS NOT NULL)",
            name="ck_task_association_target",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"], ["task.id"],
            name="fk_task_association_task_id_task", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["project.id"],
            name="fk_task_association_project_id_project", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["space_id"], ["space.id"],
            name="fk_task_association_space_id_space", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_task_association"),
        sa.UniqueConstraint("task_id", "project_id", name="uq_task_association_task_project"),
        sa.UniqueConstraint("task_id", "space_id", name="uq_task_association_task_space"),
    )
    op.create_index("ix_task_association_task_id", "task_association", ["task_id"], unique=False)
    op.create_index("ix_task_association_project_id", "task_association", ["project_id"], unique=False)
    op.create_index("ix_task_association_space_id", "task_association", ["space_id"], unique=False)


def downgrade():
    raise RuntimeError(
        "Task associations may contain user data; preserve them and restore a consistent backup instead of downgrading."
    )
