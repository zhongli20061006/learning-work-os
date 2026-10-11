"""Create domain objects and temporarily nullable additions to retained tables."""

from alembic import op

revision = "20261009_0004_domain_foundation"
down_revision = "20261009_0003"
branch_labels = None
depends_on = None


def upgrade():
    # Snapshot is frozen in this migration package; no current-model imports.
    from migrations.domain_schema import ADDITIONS, NEW_TABLES, TABLE_SQL

    connection = op.get_bind()
    for table in NEW_TABLES:
        connection.exec_driver_sql(TABLE_SQL[table])
    for table, definitions in ADDITIONS.items():
        for definition in definitions:
            connection.exec_driver_sql(f'ALTER TABLE "{table}" ADD COLUMN {definition}')


def downgrade():
    raise RuntimeError("Domain schema downgrade is unsafe; restore the consistent backup and baseline code")
