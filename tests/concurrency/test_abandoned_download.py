import asyncio

import pytest
from fastapi import FastAPI
from starlette.types import Message, Scope

from shop.catalog.models import ProductVariant


@pytest.mark.usefixtures("everybody_is_staff")
async def test_a_client_who_hangs_up_leaves_no_connection_behind(
    app: FastAPI, shirt: ProductVariant
) -> None:
    """Speaks ASGI itself, because test clients always read to the end."""
    rows_arrived = asyncio.Event()

    async def send(message: Message) -> None:
        # The first piece contains only the titles, and needs no database.
        if shirt.sku.encode() in message.get("body", b""):
            rows_arrived.set()
            # A client that does not read any further.
            await asyncio.Event().wait()

    async def receive() -> Message:
        await rows_arrived.wait()
        return {"type": "http.disconnect"}

    scope: Scope = {
        "type": "http",
        "method": "GET",
        "path": "/products/export",
        "query_string": b"",
        "headers": [],
    }
    async with asyncio.timeout(5):
        await app(scope, receive, send)

    assert rows_arrived.is_set()
    pool = app.state.sessions.kw["bind"].pool
    assert pool.checkedout() == 0
