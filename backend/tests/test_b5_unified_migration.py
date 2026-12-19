"""B5 upgrade uses synthetic data and never discards conflicts or policies."""

import shutil
import sqlite3

import pytest
from alembic import command
from test_domain_migrations import assert_valid, connect, insert, legacy_fixture, migration_config


def test_unified_upgrade_keeps_all_old_columns_and_restores_consistent_backup(tmp_path):
    path = legacy_fixture(tmp_path / "unified.db")
    command.upgrade(migration_config(path), "20261025_0018_material_library")
    backup = tmp_path / "consistent-before.db"
    with connect(path) as connection:
        names = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
                 if row[0] != "alembic_version"]
        columns = {name: [row[1] for row in connection.execute(f'PRAGMA table_info("{name}")')] for name in names}
        before = {name: sorted((tuple(row) for row in connection.execute(f'SELECT * FROM "{name}"')), key=repr)
                  for name in names}
        baseline = list(connection.iterdump())
        with sqlite3.connect(backup) as destination:
            connection.backup(destination)
    command.upgrade(migration_config(path), "20261101_0022_conversation_lock")
    with connect(path) as connection:
        for name in names:
            old_columns = ",".join(f'"{column}"' for column in columns[name])
            assert sorted((tuple(row) for row in connection.execute(f'SELECT {old_columns} FROM "{name}"')), key=repr) == before[name]
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "20261101_0022_conversation_lock"
        assert all(row[0] is None for row in connection.execute("SELECT learning_activity_id FROM session"))
        assert all(row[0] == 1 for row in connection.execute("SELECT revision FROM memory_entry"))
        assert_valid(connection)
    restored = tmp_path / "restored-before.db"
    shutil.copyfile(backup, restored)
    with connect(restored) as connection:
        assert list(connection.iterdump()) == baseline
        assert_valid(connection)


def test_policy_downgrade_requires_backup_when_policy_data_exists(tmp_path):
    path = legacy_fixture(tmp_path / "policy.db")
    command.upgrade(migration_config(path), "20261101_0021_session_references")
    with connect(path) as connection:
        insert(connection, "session_reference_state", id="policy", session_id="c1", suppressed_keys="[]", revision=1)
        baseline = list(connection.iterdump())
    with pytest.raises(RuntimeError, match="backup|restore|BACKUP"):
        command.downgrade(migration_config(path), "20261101_0020_learning_activities")
    with connect(path) as connection:
        assert list(connection.iterdump()) == baseline
        assert_valid(connection)


def test_conversation_lock_upgrade_reports_conflicting_runs_without_deleting_rows(tmp_path):
    path = legacy_fixture(tmp_path / "conflicts.db")
    command.upgrade(migration_config(path), "20261101_0021_session_references")
    with connect(path) as connection:
        for identifier in ("pending-a", "pending-b"):
            insert(connection, "execution_run", id=identifier, project_id="p1", session_id="c1",
                   kind="practice_assist", status="queued", input_data="{}")
        baseline = list(connection.iterdump())
    with pytest.raises(RuntimeError, match="B5_CONVERSATION_CONFLICT"):
        command.upgrade(migration_config(path), "20261101_0022_conversation_lock")
    with connect(path) as connection:
        assert list(connection.iterdump()) == baseline
        assert_valid(connection)
