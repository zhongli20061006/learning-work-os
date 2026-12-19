import sqlite3
from contextlib import asynccontextmanager, closing
from pathlib import Path

from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

DEFAULT_BUSY_TIMEOUT_MS = 30_000


async def begin_immediate(session: AsyncSession) -> None:
    """Start an explicit SQLite BEGIN IMMEDIATE transaction on a fresh AsyncSession.

    Calling this before the first read or write guarantees that authorization,
    version and state checks run inside the writer transaction and avoids
    SQLITE_BUSY_SNAPSHOT (517) lock-upgrade failures under WAL.
    """
    if session.in_transaction():
        raise RuntimeError("begin_immediate requires a fresh session without an active transaction.")
    await session.execute(text("BEGIN IMMEDIATE"))


@asynccontextmanager
async def write_transaction(session: AsyncSession):
    """Run a unit of work inside an explicit BEGIN IMMEDIATE transaction.

    Commits on normal exit if the transaction is still open, and rolls back on
    any exception before exiting so outer locks (such as MemoryLease) are never
    released while a SQLite write lock is still held.
    """
    await begin_immediate(session)
    try:
        yield session
        if session.in_transaction():
            await session.commit()
    except BaseException:
        if session.in_transaction():
            await session.rollback()
        raise


def migrate_database(url: str):
    """Bootstrap empty stores; populated stores require a controlled cutover."""
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    from src.config import ROOT

    config = Config(str(ROOT / "backend/alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "backend/migrations"))
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    head = ScriptDirectory.from_config(config).get_current_head()
    database_path = make_url(url).database
    if database_path and database_path != ":memory:":
        path = Path(database_path).resolve()
        if path.exists():
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
                connection.execute("PRAGMA query_only=ON")
                names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if names:
                    revisions = (
                        list(connection.execute("SELECT version_num FROM alembic_version"))
                        if "alembic_version" in names else []
                    )
                    if revisions != [(head,)]:
                        raise RuntimeError(
                            "DOMAIN_CUTOVER_REQUIRED: 已有数据库需要经过副本验证与正式切换；普通启动不会自动升级。"
                        )
    command.upgrade(config, "head")


class Database:
    def __init__(self, url: str):
        self.url = url
        self.engine = create_async_engine(url, connect_args={"timeout": 30})
        self.session = async_sessionmaker(self.engine, expire_on_commit=False)

        @event.listens_for(self.engine.sync_engine, "connect")
        def configure_sqlite(connection, _):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute(f"PRAGMA busy_timeout={DEFAULT_BUSY_TIMEOUT_MS}")
            cursor.close()

    async def create_tables(self):
        from src.models import Base

        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    async def close(self):
        await self.engine.dispose()
