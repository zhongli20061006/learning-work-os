"""Exclude chat and practice assistance on the same Session, preserving rows."""

import sqlalchemy as sa
from alembic import op

revision = "20261101_0022_conversation_lock"
down_revision = "20261101_0021_session_references"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    conflicts = connection.execute(sa.text(
        "SELECT session_id, COUNT(*) FROM execution_run "
        "WHERE kind IN ('chat','practice_assist') AND session_id IS NOT NULL "
        "AND status IN ('queued','running','awaiting_approval','awaiting_review') "
        "GROUP BY session_id HAVING COUNT(*) > 1"
    )).fetchall()
    if conflicts:
        raise RuntimeError(f"B5_CONVERSATION_CONFLICT: {len(conflicts)} Session(s) have active conflicting Runs; preserve rows.")
    op.drop_index("uq_active_session_chat", table_name="execution_run")
    op.create_index("uq_active_session_chat", "execution_run", ["session_id"], unique=True, sqlite_where=sa.text(
        "kind IN ('chat','practice_assist') AND session_id IS NOT NULL "
        "AND status IN ('queued','running','awaiting_approval','awaiting_review')"))


def downgrade():
    op.drop_index("uq_active_session_chat", table_name="execution_run")
    op.create_index("uq_active_session_chat", "execution_run", ["session_id"], unique=True, sqlite_where=sa.text(
        "kind = 'chat' AND session_id IS NOT NULL AND status IN ('queued','running','awaiting_approval')"))
