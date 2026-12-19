"""Add scoped memory facts, metadata audit and atomic operation receipts."""

import hashlib

import sqlalchemy as sa
from alembic import op

revision = "20261103_0023_memory_store"
down_revision = "20261101_0022_conversation_lock"
branch_labels = None
depends_on = None


def upgrade():
    # Definitions are frozen here; migration code never imports application models.
    with op.batch_alter_table("memory_candidate", recreate="always") as batch:
        batch.add_column(sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))
        batch.add_column(sa.Column("context_space_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("source_refs", sa.JSON(), nullable=False, server_default="[]"))
        batch.create_foreign_key("fk_memory_candidate_context_space_id_space", "space", ["context_space_id"], ["id"])
        batch.create_check_constraint(op.f("ck_memory_candidate_revision"), "revision >= 1")
        batch.create_check_constraint(op.f("ck_memory_candidate_context_space_layer"),
                                      "context_space_id IS NULL OR layer = 'project'")
    with op.batch_alter_table("memory_entry", recreate="always") as batch:
        batch.add_column(sa.Column("context_space_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("source_refs", sa.JSON(), nullable=False, server_default="[]"))
        batch.add_column(sa.Column("content_sha256", sa.String(64), nullable=False, server_default=""))
        batch.add_column(sa.Column("revoked_at", sa.String(), nullable=True))
        batch.add_column(sa.Column("revoked_reason", sa.String(), nullable=True))
        batch.add_column(sa.Column("index_dirty", sa.Boolean(), nullable=False, server_default="1"))
        batch.add_column(sa.Column("index_generation", sa.Integer(), nullable=False, server_default="0"))
        batch.create_foreign_key("fk_memory_entry_context_space_id_space", "space", ["context_space_id"], ["id"])
        batch.drop_constraint(op.f("ck_memory_entry_status"), type_="check")
        batch.create_check_constraint(op.f("ck_memory_entry_status"), "status IN ('confirmed','expired','revoked')")
        batch.create_check_constraint(op.f("ck_memory_entry_revision"), "revision >= 1")
        batch.create_check_constraint(op.f("ck_memory_entry_context_space_layer"),
                                      "context_space_id IS NULL OR layer = 'project'")
        batch.create_check_constraint(op.f("ck_memory_entry_index_generation"), "index_generation >= 0")
    connection = op.get_bind()
    for row in connection.execute(sa.text("SELECT id, content FROM memory_entry")).mappings():
        connection.execute(sa.text("UPDATE memory_entry SET content_sha256=:digest WHERE id=:identifier"),
                           {"identifier": row["id"], "digest": hashlib.sha256(row["content"].encode("utf-8")).hexdigest()})
    # Keep the original revision and cleared body; the old schema did not record a
    # deletion time. This marker makes a no-new-facts downgrade reversible.
    connection.execute(sa.text("UPDATE memory_entry SET status='revoked', revoked_reason='legacy_deleted' WHERE deleted=1"))

    op.create_table(
        "memory_audit_event",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("actor_user_id", sa.String(36), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=True),
        sa.Column("candidate_id", sa.String(36), nullable=True),
        sa.Column("memory_id", sa.String(36), nullable=True),
        sa.Column("operation", sa.String(50), nullable=False),
        sa.Column("action", sa.String(30), nullable=False),
        sa.Column("request_id", sa.String(100), nullable=False),
        sa.Column("from_revision", sa.Integer(), nullable=True),
        sa.Column("to_revision", sa.Integer(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("scope", sa.JSON(), nullable=False),
        sa.Column("source_refs", sa.JSON(), nullable=False),
        sa.Column("reason", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_memory_audit_event"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name="fk_memory_audit_event_workspace_id_workspace"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["local_user.id"], name="fk_memory_audit_event_actor_user_id_local_user"),
        sa.UniqueConstraint("workspace_id", "operation", "request_id", "action", name="uq_memory_audit_operation_action"),
    )
    op.create_index("ix_memory_audit_event_memory_id", "memory_audit_event", ["memory_id"])
    op.create_table(
        "memory_operation_request",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("updated_at", sa.String(), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("operation", sa.String(50), nullable=False),
        sa.Column("request_id", sa.String(100), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("result_refs", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_memory_operation_request"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], name="fk_memory_operation_request_workspace_id_workspace"),
        sa.UniqueConstraint("workspace_id", "operation", "request_id", name="uq_memory_operation_request"),
    )


def downgrade():
    connection = op.get_bind()
    populated = any(connection.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one() for table in (
        "memory_audit_event", "memory_operation_request"))
    candidates_changed = connection.execute(sa.text(
        "SELECT count(*) FROM memory_candidate WHERE revision <> 1 OR context_space_id IS NOT NULL OR source_refs <> '[]'"
    )).scalar_one()
    entries_changed = connection.execute(sa.text(
        "SELECT count(*) FROM memory_entry WHERE context_space_id IS NOT NULL OR source_refs <> '[]' "
        "OR index_generation <> 0 OR index_dirty <> 1 OR revoked_at IS NOT NULL "
        "OR (revoked_reason IS NOT NULL AND revoked_reason <> 'legacy_deleted') "
        "OR (status='revoked' AND (deleted <> 1 OR revoked_reason IS NULL OR revoked_reason <> 'legacy_deleted'))"
    )).scalar_one()
    if populated or candidates_changed or entries_changed:
        raise RuntimeError("BACKUP_RESTORE_REQUIRED: B6 memory facts exist; preserve them with a verified backup/restore plan.")
    connection.execute(sa.text("UPDATE memory_entry SET status='expired' WHERE status='revoked' AND revoked_reason='legacy_deleted'"))
    op.drop_table("memory_operation_request")
    op.drop_table("memory_audit_event")
    with op.batch_alter_table("memory_entry", recreate="always") as batch:
        batch.drop_constraint("fk_memory_entry_context_space_id_space", type_="foreignkey")
        for name in ("ck_memory_entry_status", "ck_memory_entry_revision", "ck_memory_entry_context_space_layer",
                     "ck_memory_entry_index_generation"):
            batch.drop_constraint(op.f(name), type_="check")
        batch.create_check_constraint(op.f("ck_memory_entry_status"), "status IN ('confirmed','expired')")
        for name in ("context_space_id", "source_refs", "content_sha256", "revoked_at", "revoked_reason",
                     "index_dirty", "index_generation"):
            batch.drop_column(name)
    with op.batch_alter_table("memory_candidate", recreate="always") as batch:
        batch.drop_constraint("fk_memory_candidate_context_space_id_space", type_="foreignkey")
        batch.drop_constraint(op.f("ck_memory_candidate_revision"), type_="check")
        batch.drop_constraint(op.f("ck_memory_candidate_context_space_layer"), type_="check")
        for name in ("revision", "context_space_id", "source_refs"):
            batch.drop_column(name)
