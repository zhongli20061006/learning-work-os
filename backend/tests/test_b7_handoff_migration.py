"""Preserve prior facts during the B7 handoff migration and restoration."""

from contextlib import closing

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from test_b6_resume_migration import backup_database, old_facts, resume_fixture
from test_domain_migrations import assert_valid, connect, migration_config

from src.database import migrate_database

PREVIOUS = "20261105_0024_learning_resume"
REVISION = "20261127_0025_learning_handoff"


def test_handoff_migration_keeps_existing_facts_and_refuses_lossy_downgrade(tmp_path):
    source = resume_fixture(tmp_path / "source.db")
    command.upgrade(migration_config(source), PREVIOUS)
    candidate = tmp_path / "candidate.db"
    backup_database(source, candidate)
    with closing(connect(source)) as connection:
        before = old_facts(connection)
    with pytest.raises(RuntimeError, match="DOMAIN_CUTOVER_REQUIRED"):
        migrate_database(f"sqlite+aiosqlite:///{candidate.as_posix()}")
    assert ScriptDirectory.from_config(migration_config(candidate)).get_heads() == [REVISION]
    command.upgrade(migration_config(candidate), REVISION)
    with closing(connect(candidate)) as connection:
        upgraded = old_facts(connection)
        assert upgraded["rows"].pop("learning_handoff_adoption") == []
        upgraded["columns"].pop("learning_handoff_adoption")
        assert upgraded == before
        assert_valid(connection)
    command.downgrade(migration_config(candidate), PREVIOUS)
    command.upgrade(migration_config(candidate), REVISION)
    with closing(connect(candidate)) as connection, connection:
        # A generated handoff stays part of the version boundary even without an adoption.
        cursor = connection.execute("UPDATE execution_run SET kind='learning_handoff' "
                                    "WHERE id=(SELECT id FROM execution_run LIMIT 1)")
        assert cursor.rowcount == 1
    with pytest.raises(RuntimeError, match="HANDOFF_DOWNGRADE_LOSS"):
        command.downgrade(migration_config(candidate), PREVIOUS)
    restored = tmp_path / "restored.db"
    backup_database(source, restored)
    with closing(connect(restored)) as connection:
        assert old_facts(connection) == before
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == PREVIOUS
        assert_valid(connection)
