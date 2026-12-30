import asyncio
from contextlib import AsyncExitStack

from fastapi import FastAPI
from httpx2 import AsyncClient
from sqlalchemy import event, text

# As many as the pool of the application has.
ORDERS = 15


async def test_a_busy_shop_says_so(app: FastAPI, client: AsyncClient) -> None:
    sessions = app.state.sessions
    async with AsyncExitStack() as stack:
        for _ in range(ORDERS):
            session = await stack.enter_async_context(sessions())
            await session.execute(text("SELECT 1"))

        response = await client.get("/products")

    assert response.status_code == 503
    assert response.headers["Retry-After"] == "5"


async def test_busy_times_do_not_open_connections_again_and_again(
    app: FastAPI, client: AsyncClient
) -> None:
    opened = 0

    def count(*_: object) -> None:
        nonlocal opened
        opened += 1

    event.listen(app.state.sessions.kw["bind"].sync_engine, "connect", count)
    for _ in range(4):
        async with asyncio.TaskGroup() as group:
            for _ in range(ORDERS):
                group.create_task(client.get("/products"))

    assert opened <= ORDERS
