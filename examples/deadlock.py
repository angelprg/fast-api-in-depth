"""Two transactions change the same two rows, in opposite order or in the same one.

Run it with `uv run python examples/deadlock.py`. It uses the configured database, but
only a table of its own that disappears afterwards.
"""

import asyncio

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from shop.config import Settings


async def change(engine: AsyncEngine, name: str, rows: str) -> str:
    try:
        async with engine.begin() as connection:
            for row in rows:
                await connection.execute(
                    text("UPDATE deadlock_example SET n = n + 1 WHERE name = :row"),
                    {"row": row},
                )
                # Long enough for the other transaction to lock its first row.
                await asyncio.sleep(0.1)
    except DBAPIError as error:
        return f"{name} fails: {str(error.orig).splitlines()[0]}"
    return f"{name} succeeds"


async def main(engine: AsyncEngine, first: str, second: str) -> list[str]:
    async with engine.begin() as connection:
        await connection.execute(text("DROP TABLE IF EXISTS deadlock_example"))
        await connection.execute(
            text("CREATE TABLE deadlock_example (name text, n int)")
        )
        await connection.execute(
            text("INSERT INTO deadlock_example VALUES ('A', 0), ('B', 0)")
        )
    for_ana, for_ben = await asyncio.gather(
        change(engine, "Ana", first), change(engine, "Ben", second)
    )
    async with engine.begin() as connection:
        await connection.execute(text("DROP TABLE deadlock_example"))
    return [for_ana, for_ben]


async def run() -> None:
    engine = create_async_engine(str(Settings().database_url))
    for first, second in [("AB", "BA"), ("AB", "AB")]:
        print(f"Ana locks {first}, Ben locks {second}:")
        for line in await main(engine, first, second):
            print(" ", line)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
