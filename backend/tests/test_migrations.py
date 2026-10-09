from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from src.config import ROOT
from src.models import Base


def test_initial_migration_upgrades_and_downgrades(tmp_path):
    database_file = tmp_path / "migration.db"
    config = Config(str(ROOT / "backend" / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{database_file.as_posix()}")
    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database_file.as_posix()}")
    schema = inspect(engine)
    assert set(Base.metadata.tables) <= set(schema.get_table_names())
    for table in Base.metadata.tables.values():
        assert {column.name for column in table.columns} == {column["name"] for column in schema.get_columns(table.name)}
    memory_columns = {column["name"]: column for column in schema.get_columns("memory_entry")}
    assert memory_columns["project_id"]["nullable"]
    engine.dispose()
    command.downgrade(config, "base")
    reopened = create_engine(f"sqlite:///{database_file.as_posix()}")
    assert inspect(reopened).get_table_names() == ["alembic_version"]
    reopened.dispose()
