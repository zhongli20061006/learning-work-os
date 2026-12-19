"""Store explicit handoff adoption without rewriting prior discussions."""

import sqlalchemy as sa
from alembic import op

revision = "20261127_0025_learning_handoff"
down_revision = "20261105_0024_learning_resume"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("learning_handoff_adoption",
        sa.Column("run_id", sa.String(36), sa.ForeignKey("execution_run.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("session.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sections", sa.JSON(), nullable=False),
        sa.UniqueConstraint("session_id", name="uq_learning_handoff_session"))


def downgrade():
    db = op.get_bind()
    if (db.execute(sa.text("SELECT 1 FROM learning_handoff_adoption LIMIT 1")).scalar()
            or db.execute(sa.text("SELECT 1 FROM execution_run WHERE kind = 'learning_handoff' LIMIT 1")).scalar()):
        raise RuntimeError("HANDOFF_DOWNGRADE_LOSS: preserve handoff facts and provider usage before downgrade.")
    op.drop_table("learning_handoff_adoption")
