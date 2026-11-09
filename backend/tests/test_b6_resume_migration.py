"""B6-C migration contracts on disposable SQLite files and consistent backups."""

import hashlib
import json
import sqlite3
from contextlib import closing

import pytest
from alembic import command
from alembic.script import ScriptDirectory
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

PREVIOUS = "20261103_0023_memory_store"
REVISION = "20261105_0024_learning_resume"
RESUME_TABLES = {"learning_resume_state", "learning_resume_request"}


def resume_fixture(path):
    legacy_fixture(path)
    command.upgrade(migration_config(path), PREVIOUS)
    return path


def old_facts(connection):
    names = tables(connection) - {"alembic_version"}
    return {
        "columns": {name: [tuple(column) for column in connection.execute(f'PRAGMA table_info("{name}")')]
                    for name in names},
        "rows": {name: table_rows(connection, name) for name in names},
    }


def backup_database(source, destination):
    with closing(connect(source)) as current, closing(sqlite3.connect(destination)) as backup:
        current.backup(backup)


def test_resume_upgrade_keeps_old_columns_rows_usage_sessions_and_restores_consistent_backup(tmp_path):
    path = resume_fixture(tmp_path / "resume-upgrade.db")
    backup = tmp_path / "before-0024.db"
    with closing(connect(path)) as connection:
        before = old_facts(connection)
        dump = list(connection.iterdump())
        assert before["rows"]["session"]
        assert before["rows"]["usage_record"]
        assert before["rows"]["budget"]
    backup_database(path, backup)

    command.upgrade(migration_config(path), REVISION)
    with closing(connect(path)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == REVISION
        assert tables(connection) - {"alembic_version"} == set(before["rows"]) | RESUME_TABLES
        for name, columns in before["columns"].items():
            assert [tuple(column) for column in connection.execute(f'PRAGMA table_info("{name}")')] == columns, name
            assert table_rows(connection, name) == before["rows"][name], name
        for name in RESUME_TABLES:
            assert table_rows(connection, name) == []
        assert_valid(connection)

    restored = tmp_path / "restored-0023.db"
    backup_database(backup, restored)
    with closing(connect(restored)) as connection:
        assert list(connection.iterdump()) == dump
        assert old_facts(connection) == before
        assert_valid(connection)


def test_empty_resume_tables_can_downgrade_to_0023_without_affecting_previous_facts(tmp_path):
    path = resume_fixture(tmp_path / "resume-empty.db")
    with closing(connect(path)) as connection:
        before = old_facts(connection)
    command.upgrade(migration_config(path), REVISION)
    command.downgrade(migration_config(path), PREVIOUS)
    with closing(connect(path)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == PREVIOUS
        assert not RESUME_TABLES.intersection(tables(connection))
        assert old_facts(connection) == before
        assert_valid(connection)


@pytest.mark.parametrize("increment", ["state", "receipt"])
def test_resume_facts_and_replay_receipts_block_lossy_downgrade(tmp_path, increment):
    path = resume_fixture(tmp_path / f"resume-guard-{increment}.db")
    command.upgrade(migration_config(path), REVISION)
    with closing(connect(path)) as connection, connection:
        space_id = connection.execute("SELECT id FROM space WHERE project_id='p1' LIMIT 1").fetchone()[0]
        if increment == "state":
            insert(connection, "learning_resume_state", space_id=space_id, project_id="p1",
                   target=json.dumps({"kind": "material", "material_id": "mat1"}),
                   locator=None, node_target=None, sessions="{}", revision=2,
                   updated_at="2026-11-05T00:00:00+00:00")
        else:
            insert(connection, "learning_resume_request", id="resume-receipt",
                   space_id=space_id, request_id="explicit-reading", request_hash="a" * 64,
                   result_revision=2)
    with closing(connect(path)) as connection:
        before = list(connection.iterdump())
    with pytest.raises(RuntimeError, match="RESUME_DOWNGRADE_LOSS"):
        command.downgrade(migration_config(path), PREVIOUS)
    with closing(connect(path)) as connection:
        assert list(connection.iterdump()) == before
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == REVISION
        assert_valid(connection)


def test_single_0024_head_bootstraps_empty_store_and_old_store_startup_is_read_only(tmp_path):
    path = resume_fixture(tmp_path / "resume-startup.db")
    with closing(connect(path)) as connection:
        before = list(connection.iterdump())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert ScriptDirectory.from_config(migration_config(path)).get_heads() == [REVISION]
    with pytest.raises(RuntimeError, match="DOMAIN_CUTOVER_REQUIRED"):
        migrate_database(f"sqlite+aiosqlite:///{path.as_posix()}")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    with closing(connect(path)) as connection:
        assert list(connection.iterdump()) == before
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == PREVIOUS

    empty = tmp_path / "resume-bootstrap.db"
    migrate_database(f"sqlite+aiosqlite:///{empty.as_posix()}")
    with closing(connect(empty)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == REVISION
        assert all(table_rows(connection, name) == [] for name in RESUME_TABLES)
        assert_valid(connection)
