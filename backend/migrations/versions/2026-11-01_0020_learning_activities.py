"""Add exact Learning activity identities without binding any legacy Sessions."""

import sqlalchemy as sa
from alembic import op

revision = "20261101_0020_learning_activities"
down_revision = "20261101_0019_memory_revision"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "learning_activity",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("space_id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("canonical_target", sa.JSON(), nullable=False),
        sa.Column("activity_key", sa.String(64), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_learning_activity"),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], ondelete="CASCADE",
                                name="fk_learning_activity_project_id_project"),
        sa.ForeignKeyConstraint(["space_id"], ["space.id"], ondelete="CASCADE",
                                name="fk_learning_activity_space_id_space"),
        sa.CheckConstraint("kind IN ('node','practice','material','exploration')", name=op.f("ck_learning_activity_kind")),
        sa.UniqueConstraint("space_id", "activity_key", name="uq_learning_activity_target"),
    )
    op.create_index("ix_learning_activity_project_id", "learning_activity", ["project_id"])
    op.create_index("ix_learning_activity_space_id", "learning_activity", ["space_id"])
    # Reflect only this frozen predecessor schema; no mutable application models.
    with op.batch_alter_table("session", recreate="always") as batch:
        batch.add_column(sa.Column("learning_activity_id", sa.String(36), nullable=True))
        batch.create_foreign_key("fk_session_learning_activity_id_learning_activity", "learning_activity",
                                 ["learning_activity_id"], ["id"], ondelete="CASCADE")
        batch.create_unique_constraint("uq_session_learning_activity", ["id", "learning_activity_id"])
        batch.create_index("ix_session_learning_activity_id", ["learning_activity_id"])
    op.create_table(
        "learning_activity_current",
        sa.Column("activity_id", sa.String(36), nullable=False),
        sa.Column("current_session_id", sa.String(36), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("activity_id", name="pk_learning_activity_current"),
        sa.ForeignKeyConstraint(["activity_id"], ["learning_activity.id"], ondelete="CASCADE",
                                name="fk_learning_activity_current_activity_id_learning_activity"),
        sa.ForeignKeyConstraint(["current_session_id", "activity_id"], ["session.id", "session.learning_activity_id"],
                                name="fk_learning_activity_current_bound_session", ondelete="CASCADE"),
        sa.CheckConstraint("revision >= 1", name=op.f("ck_learning_activity_current_revision")),
    )
    op.create_table(
        "learning_activity_request",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("space_id", sa.String(36), nullable=False),
        sa.Column("operation", sa.String(), nullable=False),
        sa.Column("request_id", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("activity_id", sa.String(36), nullable=False),
        sa.Column("session_id", sa.String(36), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_learning_activity_request"),
        sa.ForeignKeyConstraint(["space_id"], ["space.id"], ondelete="CASCADE",
                                name="fk_learning_activity_request_space_id_space"),
        sa.ForeignKeyConstraint(["activity_id"], ["learning_activity.id"], ondelete="CASCADE",
                                name="fk_learning_activity_request_activity_id_learning_activity"),
        sa.ForeignKeyConstraint(["session_id"], ["session.id"], ondelete="CASCADE",
                                name="fk_learning_activity_request_session_id_session"),
        sa.UniqueConstraint("space_id", "operation", "request_id", name="uq_learning_activity_request"),
    )
    op.create_index("ix_learning_activity_request_space_id", "learning_activity_request", ["space_id"])


def downgrade():
    connection = op.get_bind()
    if connection.execute(sa.text("SELECT count(*) FROM learning_activity")).scalar_one():
        raise RuntimeError("Learning activity data exists; downgrade requires a verified backup/restore plan.")
    op.drop_table("learning_activity_request")
    op.drop_table("learning_activity_current")
    with op.batch_alter_table("session", recreate="always") as batch:
        batch.drop_index("ix_session_learning_activity_id")
        batch.drop_constraint("uq_session_learning_activity", type_="unique")
        batch.drop_constraint("fk_session_learning_activity_id_learning_activity", type_="foreignkey")
        batch.drop_column("learning_activity_id")
    op.drop_table("learning_activity")
