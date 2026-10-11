import asyncio

from alembic import context
from sqlalchemy import create_engine, pool
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_engine_from_config

from src.models import Base

config = context.config


def include_object(obj, name, type_, reflected, compare_to):
    """Archived sources must never become active ORM/autogenerate owners."""
    return not (type_ == "table" and name.startswith("legacy_"))


def run_migrations_offline():
    context.configure(url=config.get_main_option("sqlalchemy.url"), target_metadata=Base.metadata, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def migrate(connection):
    if connection.in_transaction():
        raise RuntimeError("Migration requires a dedicated connection without an active transaction")
    sqlite = connection.dialect.name == "sqlite"
    if sqlite:
        # SQLite cannot toggle FK enforcement inside a transaction. Only this
        # maintenance connection is relaxed; application engines are untouched.
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        if connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 0:
            raise RuntimeError("Could not disable foreign keys on controlled migration connection")
        connection.commit()
    try:
        with connection.begin():
            if sqlite:
                # pysqlite legacy transaction mode otherwise autocommits DDL.
                connection.exec_driver_sql("BEGIN IMMEDIATE")
            context.configure(
                connection=connection, target_metadata=Base.metadata,
                compare_type=True, transactional_ddl=True, include_object=include_object,
            )
            with context.begin_transaction():
                context.run_migrations()
            if sqlite and connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall():
                raise RuntimeError("Migration foreign-key validation failed; transaction rolled back")
    finally:
        if sqlite:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            enabled = connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one()
            connection.commit()
            if enabled != 1:
                raise RuntimeError("Could not restore foreign keys on controlled migration connection")


async def run_migrations_online():
    engine = async_engine_from_config(config.get_section(config.config_ini_section), prefix="sqlalchemy.", poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(migrate)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
elif config.attributes.get("connection") is not None:
    migrate(config.attributes["connection"])
elif make_url(config.get_main_option("sqlalchemy.url")).get_backend_name() == "sqlite":
    # SQLite migrations require no asyncio/event-loop network plumbing.
    migration_url = make_url(config.get_main_option("sqlalchemy.url")).set(drivername="sqlite+pysqlite")
    migration_engine = create_engine(migration_url, poolclass=pool.NullPool)
    try:
        with migration_engine.connect() as migration_connection:
            migrate(migration_connection)
    finally:
        migration_engine.dispose()
else:
    asyncio.run(run_migrations_online())
