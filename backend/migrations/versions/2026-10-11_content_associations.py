"""Frozen additive content associations and temporary source-deletion protection."""

import sqlalchemy as sa
from alembic import op

revision = "20261011_0012_content_associations"
down_revision = "20261011_0011_mastery_scope"
branch_labels = None
depends_on = None


def upgrade():
    # Definitions deliberately do not import the mutable application models.
    for owner in ("material", "session", "assessment", "artifact"):
        table = f"{owner}_association"
        owner_id = f"{owner}_id"
        op.create_table(
            table,
            sa.Column(owner_id, sa.String(36), nullable=False),
            sa.Column("project_id", sa.String(36), nullable=True),
            sa.Column("space_id", sa.String(36), nullable=True),
            sa.Column("id", sa.String(36), nullable=False),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.Column("updated_at", sa.String(), nullable=False),
            sa.CheckConstraint("(project_id IS NOT NULL AND space_id IS NULL) OR (project_id IS NULL AND space_id IS NOT NULL)", name=f"ck_{table}_target"),
            sa.ForeignKeyConstraint([owner_id], [f"{owner}.id"], name=f"fk_{table}_{owner_id}_{owner}", ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["project_id"], ["project.id"], name=f"fk_{table}_project_id_project", ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["space_id"], ["space.id"], name=f"fk_{table}_space_id_space", ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id", name=f"pk_{table}"),
            sa.UniqueConstraint(owner_id, "project_id", name=f"uq_{table}_owner_project"),
            sa.UniqueConstraint(owner_id, "space_id", name=f"uq_{table}_owner_space"),
        )
        for column in (owner_id, "project_id", "space_id"):
            op.create_index(f"ix_{table}_{column}", table, [column], unique=False)
    op.create_table(
        "content_retention",
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("content_id", sa.String(36), nullable=False),
        sa.Column("source_project_id", sa.String(36), nullable=False),
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.CheckConstraint("kind IN ('material','session','evidence','artifact','graph')", name="ck_content_retention_kind"),
        sa.ForeignKeyConstraint(["source_project_id"], ["project.id"], name="fk_content_retention_source_project_id_project", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_content_retention"),
        sa.UniqueConstraint("kind", "content_id", "source_project_id", name="uq_content_retention_source"),
    )
    for column in ("content_id", "source_project_id"):
        op.create_index(f"ix_content_retention_{column}", "content_retention", [column], unique=False)
    connection = op.get_bind()
    if connection.dialect.name == "sqlite":
        if connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("Content association foreign key check failed")
        if connection.exec_driver_sql("PRAGMA integrity_check").scalar() != "ok":
            raise RuntimeError("Content association integrity check failed")


def downgrade():
    raise RuntimeError("Content associations and retention may contain user data; restore a consistent backup instead of downgrading.")
