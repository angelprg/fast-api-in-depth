import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

# PostgreSQL knows what each of its connections is doing at the moment.
WAITING = text(
    "SELECT count(*) FROM pg_stat_activity"
    " WHERE datname = current_database() AND wait_event_type = 'Lock'"
)


async def until_somebody_waits_for_a_lock(engine: AsyncEngine) -> None:
    """Return when a transaction is waiting for another one.

    Tests for races use this to force the order of events. With `sleep`, they would
    depend on luck.
    """
    async with asyncio.timeout(5), engine.connect() as connection:
        while not await connection.scalar(WAITING):
            await connection.rollback()
            await asyncio.sleep(0.01)
