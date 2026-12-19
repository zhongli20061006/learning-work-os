"""Add immutable-candidate planning coordination and request receipts."""

import sqlalchemy as sa
from alembic import op

revision = "20261023_0016_plan_workspace"
down_revision = "20261016_0015_node_resources"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("learning_graph_version", sa.Column("goal", sa.Text(), nullable=True))
    op.create_table("learning_plan_session",
        sa.Column("session_id", sa.String(36), sa.ForeignKey("session.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("graph_id", sa.String(36), sa.ForeignKey("learning_graph.id", ondelete="CASCADE"), nullable=False),
        sa.Column("started_from_version_id", sa.String(36), sa.ForeignKey("learning_graph_version.id")))
    op.create_index("ix_learning_plan_session_graph_id", "learning_plan_session", ["graph_id"])
    op.create_table("learning_plan_workspace",
        sa.Column("graph_id", sa.String(36), sa.ForeignKey("learning_graph.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("session.id"), nullable=False, unique=True),
        sa.Column("candidate_version_id", sa.String(36), sa.ForeignKey("learning_graph_version.id")),
        sa.Column("base_active_version_id", sa.String(36), sa.ForeignKey("learning_graph_version.id")),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.CheckConstraint("revision >= 1", name="ck_learning_plan_workspace_revision"))
    op.create_table("learning_plan_request",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("graph_id", sa.String(36), sa.ForeignKey("learning_graph.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("session.id"), nullable=False),
        sa.Column("operation", sa.String(20), nullable=False),
        sa.Column("request_id", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("result_refs", sa.JSON(), nullable=False),
        sa.UniqueConstraint("graph_id", "operation", "request_id", name="uq_plan_request"))
    op.create_index("ix_learning_plan_request_graph_id", "learning_plan_request", ["graph_id"])


def downgrade():
    op.drop_table("learning_plan_request")
    op.drop_table("learning_plan_workspace")
    op.drop_table("learning_plan_session")
    op.drop_column("learning_graph_version", "goal")
