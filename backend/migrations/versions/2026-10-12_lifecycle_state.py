"""Add independent lifecycle state to Project and Space."""

import sqlalchemy as sa
from alembic import op

revision = "20261012_0013_lifecycle_state"
down_revision = "20261011_0012_content_associations"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("project", "space"):
        with op.batch_alter_table(table, recreate="always") as batch:
            batch.add_column(sa.Column("lifecycle_state", sa.String(), nullable=False, server_default="active"))
            batch.add_column(sa.Column("lifecycle_revision", sa.Integer(), nullable=False, server_default="1"))
            batch.create_check_constraint(
                f"ck_{table}_lifecycle_state",
                "lifecycle_state IN ('active','archived','deleted_pending','deleted')",
            )
            batch.create_check_constraint(
                f"ck_{table}_lifecycle_revision",
                "lifecycle_revision >= 1",
            )
    connection = op.get_bind()
    if connection.dialect.name == "sqlite" and connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError("Lifecycle state migration foreign-key check failed")


def downgrade():
    raise RuntimeError("Lifecycle state is part of the audited domain contract; restore a consistent backup instead of downgrading.")
