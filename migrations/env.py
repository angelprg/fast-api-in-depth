"""Alembic runs this file for every command that needs the database or the models."""

import asyncio

from alembic import context
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from shop.config import Settings
from shop.models import Base


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def connect_and_run_migrations() -> None:
    engine = create_async_engine(str(Settings().database_url))
    async with engine.connect() as connection:
        # Alembic is synchronous. `run_sync` lets it use an async connection.
        await connection.run_sync(run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    # `alembic upgrade head --sql` prints the SQL instead of running it.
    context.configure(
        url=str(Settings().database_url),
        target_metadata=Base.metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()
elif (connection := context.config.attributes.get("connection")) is not None:
    # The tests pass a connection of their own.
    run_migrations(connection)
else:
    asyncio.run(connect_and_run_migrations())
