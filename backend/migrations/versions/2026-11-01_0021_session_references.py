"""Session-local source inheritance policy; historical references remain untouched."""

import sqlalchemy as sa
from alembic import op

revision = "20261101_0021_session_references"
down_revision = "20261101_0020_learning_activities"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "session_reference_state",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(36), nullable=False),
        sa.Column("suppressed_keys", sa.JSON(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_session_reference_state"),
        sa.ForeignKeyConstraint(["session_id"], ["session.id"], ondelete="CASCADE",
                                name="fk_session_reference_state_session_id_session"),
        sa.CheckConstraint("revision >= 1", name="ck_session_reference_state_revision"),
    )
    op.create_index("ix_session_reference_state_session_id", "session_reference_state", ["session_id"], unique=True)
    op.create_table(
        "session_reference_policy_receipt",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(36), nullable=False),
        sa.Column("request_id", sa.String(100), nullable=False),
        sa.Column("signature", sa.String(64), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_session_reference_policy_receipt"),
        sa.ForeignKeyConstraint(["session_id"], ["session.id"], ondelete="CASCADE",
                                name="fk_session_reference_policy_receipt_session_id_session"),
        sa.UniqueConstraint("session_id", "request_id", name="uq_reference_policy_request"),
    )
    op.create_index("ix_session_reference_policy_receipt_session_id", "session_reference_policy_receipt", ["session_id"])


def downgrade():
    connection = op.get_bind()
    if any(connection.execute(sa.text(f"SELECT COUNT(*) FROM {name}")).scalar_one() for name in (
        "session_reference_state", "session_reference_policy_receipt")):
        raise RuntimeError("BACKUP_RESTORE_REQUIRED: reference policy history exists; use a verified backup and preserve increments.")
    op.drop_table("session_reference_policy_receipt")
    op.drop_table("session_reference_state")
