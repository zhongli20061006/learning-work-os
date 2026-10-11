"""Add associations from independent Learning items to Projects and Spaces."""

import sqlalchemy as sa
from alembic import op

revision = "20261010_0009_learning_associations"
down_revision = "20261010_0008_work_identity"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "learning_graph_association",
        sa.Column("graph_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("space_id", sa.String(length=36), nullable=True),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint(
            "(project_id IS NOT NULL AND space_id IS NULL) OR "
            "(project_id IS NULL AND space_id IS NOT NULL)",
            name="ck_learning_graph_association_target",
        ),
        sa.ForeignKeyConstraint(
            ["graph_id"], ["learning_graph.id"],
            name="fk_learning_graph_association_graph_id_learning_graph", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["project.id"],
            name="fk_learning_graph_association_project_id_project", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["space_id"], ["space.id"],
            name="fk_learning_graph_association_space_id_space", ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_learning_graph_association"),
        sa.UniqueConstraint("graph_id", "project_id", name="uq_learning_association_graph_project"),
        sa.UniqueConstraint("graph_id", "space_id", name="uq_learning_association_graph_space"),
    )
    op.create_index(
        "ix_learning_graph_association_graph_id", "learning_graph_association", ["graph_id"], unique=False,
    )
    op.create_index(
        "ix_learning_graph_association_project_id", "learning_graph_association", ["project_id"], unique=False,
    )
    op.create_index(
        "ix_learning_graph_association_space_id", "learning_graph_association", ["space_id"], unique=False,
    )


def downgrade():
    raise RuntimeError(
        "Learning associations may contain user data; preserve them and restore a consistent backup instead of downgrading."
    )
