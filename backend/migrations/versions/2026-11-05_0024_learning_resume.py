"""Add exact resume metadata without rewriting existing activities or Sessions."""
import sqlalchemy as sa
from alembic import op

revision = "20261105_0024_learning_resume"
down_revision = "20261103_0023_memory_store"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("learning_resume_state",
        sa.Column("space_id", sa.String(), sa.ForeignKey("space.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("project_id", sa.String(), sa.ForeignKey("project.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target", sa.JSON(), nullable=False),
        sa.Column("locator", sa.JSON(), nullable=True),
        sa.Column("node_target", sa.JSON(), nullable=True),
        sa.Column("sessions", sa.JSON(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("revision >= 1", name=op.f("ck_learning_resume_state_revision")))
    op.create_table("learning_resume_request",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("space_id", sa.String(), sa.ForeignKey("space.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_id", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("result_revision", sa.Integer(), nullable=False),
        sa.UniqueConstraint("space_id", "request_id", name="uq_learning_resume_request"),
        sa.CheckConstraint("result_revision >= 1", name=op.f("ck_learning_resume_request_result_revision")))
    op.create_index("ix_learning_resume_request_space_id", "learning_resume_request", ["space_id"])


def downgrade():
    db = op.get_bind()
    count = sum(db.execute(sa.text("SELECT COUNT(*) FROM " + table)).scalar_one()
                for table in ("learning_resume_state", "learning_resume_request"))
    if count:
        raise RuntimeError("RESUME_DOWNGRADE_LOSS: preserve resume positions and receipts before downgrade.")
    op.drop_index("ix_learning_resume_request_space_id", table_name="learning_resume_request")
    op.drop_table("learning_resume_request")
    op.drop_table("learning_resume_state")
