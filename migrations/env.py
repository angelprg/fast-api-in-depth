"""Alembic runs this file for every command that needs the database or the models."""

import asyncio
import time

from alembic import context
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from shop.config import Settings
from shop.models import Base

# How long a migration may wait for a lock. Everybody who comes later waits behind it,
# so this is also how long it may stop the shop.
LOCK_TIMEOUT = "500ms"
PAUSE_IN_SECONDS = 2
ATTEMPTS = 30
LOCK_NOT_AVAILABLE = "55P03"


def run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        # Each migration is saved when it is done, and gives its locks back. By default,
        # all of them would share one transaction.
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_patiently(connection: Connection) -> None:
    """Give up quickly, let the others pass, and try again a moment later."""
    connection.execute(text(f"SET lock_timeout = '{LOCK_TIMEOUT}'"))
    connection.commit()
    for attempt in range(1, ATTEMPTS + 1):
        try:
            run_migrations(connection)
        except DBAPIError as error:
            code = getattr(error.orig, "sqlstate", None)
            if code != LOCK_NOT_AVAILABLE or attempt == ATTEMPTS:
                raise
            connection.rollback()
            print(f"The table is busy. Next attempt in {PAUSE_IN_SECONDS} seconds.")
            time.sleep(PAUSE_IN_SECONDS)
        else:
            return


async def connect_and_run_migrations() -> None:
    engine = create_async_engine(str(Settings().database_url))
    async with engine.connect() as connection:
        # Alembic is synchronous. `run_sync` lets it use an async connection.
        await connection.run_sync(run_migrations_patiently)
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
