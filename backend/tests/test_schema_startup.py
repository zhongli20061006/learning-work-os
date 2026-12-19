"""A normal application start must not perform the domain cutover."""

import sqlite3

import pytest
from alembic import command
from alembic.config import Config

from src import database
from src.config import ROOT


def legacy_database(path):
    config = Config(str(ROOT / "backend/alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "backend/migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "20261009_0003")


def test_normal_start_refuses_domain_upgrade_and_preserves_legacy_database(tmp_path):
    path = tmp_path / "legacy.db"
    legacy_database(path)
    with sqlite3.connect(path) as connection:
        before = list(connection.iterdump())
    migrate = getattr(database, "migrate_database", None)
    assert migrate is not None, "startup schema upgrade must have a shared guarded owner"
    with pytest.raises(RuntimeError, match="DOMAIN_CUTOVER_REQUIRED"):
        migrate(f"sqlite+aiosqlite:///{path.as_posix()}")
    with sqlite3.connect(path) as connection:
        assert list(connection.iterdump()) == before


def test_normal_start_refuses_previous_learning_schema_without_mutation(tmp_path):
    path = tmp_path / "previous-domain.db"
    config = Config(str(ROOT / "backend/alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "backend/migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "20261009_0006_domain_constraints")
    with sqlite3.connect(path) as connection:
        before = list(connection.iterdump())
    with pytest.raises(RuntimeError, match="DOMAIN_CUTOVER_REQUIRED"):
        database.migrate_database(f"sqlite+aiosqlite:///{path.as_posix()}")
    with sqlite3.connect(path) as connection:
        assert list(connection.iterdump()) == before


def test_new_database_can_bootstrap_the_current_schema(tmp_path):
    path = tmp_path / "new.db"
    migrate = getattr(database, "migrate_database", None)
    assert migrate is not None, "startup schema upgrade must have a shared guarded owner"
    migrate(f"sqlite+aiosqlite:///{path.as_posix()}")
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchall() == [
            ("20261128_0026_page_images",),
        ]
        assert connection.execute("SELECT count(*) FROM local_user").fetchone()[0] == 1
    migrate(f"sqlite+aiosqlite:///{path.as_posix()}")


def test_normal_start_refuses_accepted_learning_schema_without_mutation(tmp_path):
    path = tmp_path / "accepted-learning.db"
    config = Config(str(ROOT / "backend/alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "backend/migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "20261010_0007_learning_identity")
    with sqlite3.connect(path) as connection:
        before = list(connection.iterdump())
    with pytest.raises(RuntimeError, match="DOMAIN_CUTOVER_REQUIRED"):
        database.migrate_database(f"sqlite+aiosqlite:///{path.as_posix()}")
    with sqlite3.connect(path) as connection:
        assert list(connection.iterdump()) == before


def test_normal_start_refuses_accepted_mastery_schema_without_mutation(tmp_path):
    path = tmp_path / "accepted-mastery.db"
    config = Config(str(ROOT / "backend/alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "backend/migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}")
    command.upgrade(config, "20261011_0011_mastery_scope")
    with sqlite3.connect(path) as connection:
        before = list(connection.iterdump())
    with pytest.raises(RuntimeError, match="DOMAIN_CUTOVER_REQUIRED"):
        database.migrate_database(f"sqlite+aiosqlite:///{path.as_posix()}")
    with sqlite3.connect(path) as connection:
        assert list(connection.iterdump()) == before
