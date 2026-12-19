"""Validate imports, freeze active constraints and retire source-only tables."""

import sqlalchemy as sa
from alembic import op

revision = "20261009_0006_domain_constraints"
down_revision = "20261009_0005_domain_backfill"
branch_labels = None
depends_on = None

RETIRED = ("conversation", "roadmap_version", "learning_state", "exercise", "exercise_attempt")


def upgrade():
    from migrations.domain_schema import COLUMNS, INDEX_SQL, RETAINED_TABLES, TABLE_SQL

    connection = op.get_bind()
    if connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 0:
        raise RuntimeError("Domain constraints require the controlled FK-disabled migration connection")
    missing = connection.execute(sa.text("SELECT count(*) FROM message WHERE session_id IS NULL OR seq IS NULL")).scalar_one()
    if missing:
        raise RuntimeError("Historical messages are not fully mapped; constraints were not applied")
    # The database provides strict NOT NULL/CHECK/UNIQUE/FK validation during
    # copying, followed by FK/integrity checks before committing all revisions.
    for table in RETAINED_TABLES:
        temporary = f"_domain_new_{table}"
        ddl = TABLE_SQL[table].replace(f"CREATE TABLE {table} (", f'CREATE TABLE "{temporary}" (', 1)
        if ddl == TABLE_SQL[table]:
            raise RuntimeError("Frozen migration table declaration is invalid")
        connection.exec_driver_sql(ddl)
        columns = ", ".join(f'"{column}"' for column in COLUMNS[table])
        connection.exec_driver_sql(f'INSERT INTO "{temporary}" ({columns}) SELECT {columns} FROM "{table}"')
        connection.exec_driver_sql(f'DROP TABLE "{table}"')
        connection.exec_driver_sql(f'ALTER TABLE "{temporary}" RENAME TO "{table}"')
    for table in RETIRED:
        connection.exec_driver_sql(f'ALTER TABLE "{table}" RENAME TO "legacy_{table}"')
    for indexes in INDEX_SQL.values():
        for sql in indexes:
            connection.exec_driver_sql(sql)
    if connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError("Domain constraints foreign-key check failed")
    if connection.exec_driver_sql("PRAGMA integrity_check").scalar_one() != "ok":
        raise RuntimeError("Domain constraints integrity check failed")


def downgrade():
    raise RuntimeError("Domain data downgrade is unsafe; restore the consistent backup and baseline code")
