"""Add the explicit mastery scope to mastery_state and backfill every existing row."""

from alembic import op

revision = "20261011_0011_mastery_scope"
down_revision = "20261010_0010_task_associations"
branch_labels = None
depends_on = None

# Frozen definitions: this revision must not import mutable application models.
TEMPORARY = "_s2a_new_mastery_state"
# SQLite cannot alter a UNIQUE constraint in place, so the table is rebuilt.
TABLE_SQL = """
CREATE TABLE _s2a_new_mastery_state (
    user_id VARCHAR(36) NOT NULL,
    node_id VARCHAR(36) NOT NULL,
    competency_version INTEGER NOT NULL,
    scope_key VARCHAR NOT NULL,
    level VARCHAR NOT NULL,
    revision INTEGER NOT NULL,
    source VARCHAR NOT NULL,
    confirmed_at VARCHAR,
    project_id VARCHAR(36) NOT NULL,
    id VARCHAR(36) NOT NULL,
    created_at VARCHAR NOT NULL,
    updated_at VARCHAR NOT NULL,
    CONSTRAINT pk_mastery_state PRIMARY KEY (id),
    CONSTRAINT uq_mastery_user_node_competency_scope UNIQUE (user_id, node_id, competency_version, scope_key),
    CONSTRAINT ck_mastery_state_scope CHECK (
        scope_key = 'general'
        OR (scope_key LIKE 'project:_%' AND length(scope_key) <= 64)
    ),
    CONSTRAINT ck_mastery_state_level CHECK (level IN ('unknown','learning','understood','applied','mastered')),
    CONSTRAINT ck_mastery_state_positive_versions CHECK (revision >= 1 AND competency_version >= 1),
    CONSTRAINT fk_mastery_state_user_id_local_user FOREIGN KEY (user_id) REFERENCES local_user (id),
    CONSTRAINT fk_mastery_state_node_id_learning_node FOREIGN KEY (node_id)
        REFERENCES learning_node (id) ON DELETE CASCADE,
    CONSTRAINT fk_mastery_state_project_id_project FOREIGN KEY (project_id)
        REFERENCES project (id) ON DELETE CASCADE
)
"""
# Rebuilt after the rename: dropping the old table drops its indexes with it, and the
# frozen 0006 index names must stay identical so later revisions keep their contract.
INDEX_SQL = (
    "CREATE INDEX ix_mastery_state_user_id ON mastery_state (user_id)",
    "CREATE INDEX ix_mastery_state_node_id ON mastery_state (node_id)",
    "CREATE INDEX ix_mastery_state_project_id ON mastery_state (project_id)",
)


def upgrade():
    connection = op.get_bind()
    if connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 0:
        raise RuntimeError("Mastery scope requires the controlled FK-disabled migration connection")
    if connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError("Mastery scope requires valid mastery ownership before rebuilding")
    columns = [row[1] for row in connection.exec_driver_sql("PRAGMA table_info('mastery_state')")]
    if "scope_key" in columns:
        raise RuntimeError("Mastery scope is already applied; migration refused")
    count = connection.exec_driver_sql("SELECT count(*) FROM mastery_state").scalar_one()
    # Existing rows may only be attributed to the Project they already belonged to.
    # No general row is ever manufactured here: evidence and association never
    # change mastery state on their own.
    if connection.exec_driver_sql(
        "SELECT count(*) FROM mastery_state WHERE project_id IS NULL OR project_id = ''"
    ).scalar_one():
        raise RuntimeError("Mastery scope cannot resolve an owning Project; migration refused")
    quoted = ", ".join(f'"{column}"' for column in columns)
    connection.exec_driver_sql(TABLE_SQL)
    connection.exec_driver_sql(
        f'INSERT INTO "{TEMPORARY}" ({quoted}, scope_key) '
        f"SELECT {quoted}, 'project:' || project_id FROM mastery_state"
    )
    if connection.exec_driver_sql(f'SELECT count(*) FROM "{TEMPORARY}"').scalar_one() != count:
        raise RuntimeError("Mastery scope row count mismatch; migration refused")
    if connection.exec_driver_sql(
        f'SELECT {quoted} FROM "mastery_state" EXCEPT SELECT {quoted} FROM "{TEMPORARY}"'
    ).first() is not None:
        raise RuntimeError("Mastery scope value mismatch; migration refused")
    if connection.exec_driver_sql(
        f'SELECT {quoted} FROM "{TEMPORARY}" EXCEPT SELECT {quoted} FROM "mastery_state"'
    ).first() is not None:
        raise RuntimeError("Mastery scope value mismatch; migration refused")
    if connection.exec_driver_sql(
        "SELECT count(*) FROM mastery_state m WHERE NOT EXISTS "
        "(SELECT 1 FROM project p WHERE p.id = m.project_id)"
    ).scalar_one():
        raise RuntimeError("Mastery scope ownership is unresolved; migration refused")
    connection.exec_driver_sql('DROP TABLE "mastery_state"')
    connection.exec_driver_sql(f'ALTER TABLE "{TEMPORARY}" RENAME TO "mastery_state"')
    for statement in INDEX_SQL:
        connection.exec_driver_sql(statement)
    if connection.exec_driver_sql(
        "SELECT count(*) FROM mastery_state WHERE scope_key != 'project:' || project_id"
    ).scalar_one():
        raise RuntimeError("Mastery scope backfill is incomplete; migration refused")
    if connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError("Mastery scope foreign-key validation failed")
    if connection.exec_driver_sql("PRAGMA integrity_check").scalar_one() != "ok":
        raise RuntimeError("Mastery scope integrity validation failed")


def downgrade():
    raise RuntimeError(
        "Mastery scope may contain user state; restore the consistent backup and baseline code instead of downgrading."
    )
