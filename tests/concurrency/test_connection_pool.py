from contextlib import AsyncExitStack

from fastapi import FastAPI
from httpx2 import AsyncClient
from sqlalchemy import text

# The default pool of SQLAlchemy has 5 connections, and opens up to 10 more.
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
