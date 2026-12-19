"""Store web reference links against stable learning node identities."""

import sqlalchemy as sa
from alembic import op

revision = "20261016_0015_node_resources"
down_revision = "20261012_0014_content_lifecycle"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "learning_node_resource",
        sa.Column("node_id", sa.String(36), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("length(trim(title)) BETWEEN 1 AND 200", name="ck_learning_node_resource_title"),
        sa.CheckConstraint("length(trim(url)) BETWEEN 1 AND 2048", name="ck_learning_node_resource_url"),
        sa.CheckConstraint("revision >= 1", name="ck_learning_node_resource_revision"),
        sa.ForeignKeyConstraint(["node_id"], ["learning_node.id"], ondelete="CASCADE",
                                name="fk_learning_node_resource_node_id_learning_node"),
        sa.PrimaryKeyConstraint("id", name="pk_learning_node_resource"),
        sa.UniqueConstraint("node_id", "url", name="uq_learning_node_resource_url"),
    )
    op.create_index(
        "ix_learning_node_resource_node_created",
        "learning_node_resource",
        ["node_id", "created_at"],
        unique=False,
    )


def downgrade():
    raise RuntimeError(
        "Learning resource links are user data; retain the additive migration and restore a consistent backup instead of downgrading."
    )
