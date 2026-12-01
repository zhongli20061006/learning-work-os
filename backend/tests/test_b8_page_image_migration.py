"""Preserve prior facts during the B8 page-image migration and restoration."""

from contextlib import closing

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from test_b6_resume_migration import backup_database, old_facts, resume_fixture
from test_domain_migrations import assert_valid, connect, insert, migration_config

from src.database import migrate_database

PREVIOUS = "20261127_0025_learning_handoff"
REVISION = "20261128_0026_page_images"


def test_page_image_migration_keeps_existing_facts_and_refuses_lossy_downgrade(tmp_path):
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
        for added_table in ("material_page_image", "page_image_budget"):
            assert upgraded["rows"].pop(added_table) == []
            upgraded["columns"].pop(added_table)
        added = ("daily_page_image_token_limit", "daily_page_image_call_limit")
        column_names = [col[1] for col in upgraded["columns"]["provider_config"]]
        for column in added:
            assert column in column_names
        upgraded["columns"]["provider_config"] = [
            col for col in upgraded["columns"]["provider_config"] if col[1] not in added
        ]
        before_count = len(before["columns"]["provider_config"])
        upgraded["rows"]["provider_config"] = [
            row[:before_count] for row in upgraded["rows"]["provider_config"]
        ]
        assert upgraded == before
        assert_valid(connection)
    command.downgrade(migration_config(candidate), PREVIOUS)
    command.upgrade(migration_config(candidate), REVISION)
    with closing(connect(candidate)) as connection, connection:
        connection.execute(
            "INSERT INTO page_image_budget (id, day, used_tokens, reserved_tokens, "
            "used_calls, reserved_calls, created_at, updated_at) "
            "VALUES ('b8-day', '2026-11-28', 1200, 0, 1, 0, '2026-11-28T00:00:00Z', '2026-11-28T00:00:00Z')"
        )
    with pytest.raises(RuntimeError, match="PAGE_IMAGE_DOWNGRADE_LOSS"):
        command.downgrade(migration_config(candidate), PREVIOUS)
    restored = tmp_path / "restored.db"
    backup_database(source, restored)
    with closing(connect(restored)) as connection:
        assert old_facts(connection) == before
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == PREVIOUS
        assert_valid(connection)


@pytest.mark.parametrize("field", ["daily_page_image_token_limit", "daily_page_image_call_limit"])
def test_custom_image_limits_refuse_downgrade_without_other_image_data(tmp_path, field):
    candidate = tmp_path / "custom-0026.db"
    command.upgrade(migration_config(candidate), REVISION)
    with closing(connect(candidate)) as connection, connection:
        insert(connection, "provider_config", id="provider", provider="deepseek", **{field: 17})
        before = list(connection.iterdump())
    with pytest.raises(RuntimeError, match="PAGE_IMAGE_DOWNGRADE_LOSS"):
        command.downgrade(migration_config(candidate), PREVIOUS)
    with closing(connect(candidate)) as connection:
        assert list(connection.iterdump()) == before
