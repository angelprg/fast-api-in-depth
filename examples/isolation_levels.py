"""Two transactions that are correct on their own break a rule together.

Run it with `uv run python examples/isolation_levels.py`. It uses the configured
database, but only a table of its own that disappears afterwards.
"""

import asyncio

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from shop.config import Settings

LEVELS = ["READ COMMITTED", "REPEATABLE READ", "SERIALIZABLE"]
LIMIT = 3


async def add_order(engine: AsyncEngine, both_have_counted: asyncio.Barrier) -> str:
    try:
        async with engine.begin() as connection:
            count = await connection.scalar(text("SELECT count(*) FROM example_orders"))
            # Continues when the other transaction has arrived here as well.
            await both_have_counted.wait()
            if count < LIMIT:
                await connection.execute(
                    text("INSERT INTO example_orders DEFAULT VALUES")
                )
    except DBAPIError as error:
        return str(error.orig).splitlines()[0]
    return "ok"


async def main(engine: AsyncEngine, level: str) -> tuple[int, list[str]]:
    """Return the number of orders at the end, and what the transactions reported."""
    async with engine.begin() as connection:
        await connection.execute(text("DROP TABLE IF EXISTS example_orders"))
        await connection.execute(
            text("CREATE TABLE example_orders (id int GENERATED ALWAYS AS IDENTITY)")
        )
        for _ in range(LIMIT - 1):
            await connection.execute(text("INSERT INTO example_orders DEFAULT VALUES"))

    # Another view of the same engine, with the same connections.
    isolated = engine.execution_options(isolation_level=level)
    barrier = asyncio.Barrier(2)
    results = await asyncio.gather(
        add_order(isolated, barrier), add_order(isolated, barrier)
    )
    async with engine.begin() as connection:
        count = await connection.scalar(text("SELECT count(*) FROM example_orders"))
        await connection.execute(text("DROP TABLE example_orders"))
    return count or 0, sorted(results)


async def run() -> None:
    engine = create_async_engine(str(Settings().database_url))
    for level in LEVELS:
        count, results = await main(engine, level)
        print(f"{level}: {count} orders, and {LIMIT} are allowed")
        for result in results:
            print("  ", result)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
