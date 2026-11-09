"""0019 is additive; all exercises below use disposable synthetic databases."""

import shutil

import pytest
from alembic import command
from test_domain_migrations import (
    assert_valid,
    connect,
    insert,
    legacy_fixture,
    migration_config,
    table_rows,
    tables,
)

from src.database import migrate_database

PREVIOUS = "20261025_0018_material_library"
REVISION = "20261101_0019_memory_revision"


def test_memory_revision_migration_preserves_data_and_backup_restores(tmp_path):
    path = legacy_fixture(tmp_path / "synthetic.db")
    command.upgrade(migration_config(path), PREVIOUS)
    with connect(path) as connection:
        workspace = connection.execute("SELECT workspace_id FROM project WHERE id='p1'").fetchone()[0]
        insert(connection, "memory_entry", id="confirmed-memory", project_id="p1", workspace_id=workspace,
               layer="project", content="retained memory", source="user", candidate_id="original", status="confirmed")
        columns = [column[1] for column in connection.execute("PRAGMA table_info(memory_entry)")]
        before = {name: table_rows(connection, name) for name in tables(connection) - {"alembic_version"}}
        baseline = list(connection.iterdump())
    backup = tmp_path / "before-0019.db"
    shutil.copyfile(path, backup)
    url = f"sqlite+aiosqlite:///{path.as_posix()}"
    with pytest.raises(RuntimeError, match="DOMAIN_CUTOVER_REQUIRED"):
        migrate_database(url)
    with connect(path) as connection:
        assert list(connection.iterdump()) == baseline
    command.upgrade(migration_config(path), REVISION)
    with connect(path) as connection:
        assert all(row[0] == 1 for row in connection.execute("SELECT revision FROM memory_entry"))
        old_columns = ",".join(f'"{column}"' for column in columns)
        assert sorted((tuple(row) for row in connection.execute(f"SELECT {old_columns} FROM memory_entry")),
                      key=repr) == before["memory_entry"]
        assert {name: table_rows(connection, name) for name in before if name != "memory_entry"} == {
            name: rows for name, rows in before.items() if name != "memory_entry"}
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == REVISION
        assert_valid(connection)
    command.downgrade(migration_config(path), PREVIOUS)
    with connect(path) as connection:
        assert [column[1] for column in connection.execute("PRAGMA table_info(memory_entry)")] == columns
        assert {name: table_rows(connection, name) for name in before} == before
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == PREVIOUS
        assert_valid(connection)
    restored = tmp_path / "restored.db"
    shutil.copyfile(backup, restored)
    with connect(restored) as connection:
        assert list(connection.iterdump()) == baseline
        assert_valid(connection)
