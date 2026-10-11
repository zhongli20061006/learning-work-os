import sqlite3

from alembic import command
from sqlalchemy import create_engine, inspect

from src.models import Base
from tests.test_domain_migrations import LEGACY_REVISION, assert_valid, connect, migration_config


def test_initial_migration_upgrades_and_explicit_backup_restores(tmp_path):
    database_file = tmp_path / "migration.db"
    backup_file = tmp_path / "before-domain.db"
    config = migration_config(database_file)
    command.upgrade(config, LEGACY_REVISION)
    with connect(database_file) as source, sqlite3.connect(backup_file) as backup:
        source.backup(backup)
        baseline = list(source.iterdump())
    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database_file.as_posix()}")
    schema = inspect(engine)
    assert set(Base.metadata.tables) <= set(schema.get_table_names())
    for table in Base.metadata.tables.values():
        physical_columns = {column["name"]: column for column in schema.get_columns(table.name)}
        assert {column.name for column in table.columns} == set(physical_columns)
        for column in table.columns:
            assert column.nullable == physical_columns[column.name]["nullable"]
            assert column.type._type_affinity == physical_columns[column.name]["type"]._type_affinity
        assert {index.name for index in table.indexes} == {
            index["name"] for index in schema.get_indexes(table.name)
        }
        assert schema.get_pk_constraint(table.name)["name"] == table.primary_key.name
        assert {constraint.name for constraint in table.foreign_key_constraints} == {
            constraint["name"] for constraint in schema.get_foreign_keys(table.name)
        }
    memory_columns = {column["name"]: column for column in schema.get_columns("memory_entry")}
    assert memory_columns["project_id"]["nullable"]
    engine.dispose()
    with sqlite3.connect(backup_file) as backup, sqlite3.connect(database_file) as restored:
        backup.backup(restored)
    with connect(database_file) as restored:
        assert list(restored.iterdump()) == baseline
        assert restored.execute("SELECT version_num FROM alembic_version").fetchone()[0] == LEGACY_REVISION
        assert_valid(restored)
