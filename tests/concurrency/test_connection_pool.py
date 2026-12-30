import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack, suppress

from fastapi import FastAPI
from httpx2 import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product, ProductVariant
from shop.inventory.models import StockItem
from shop.orders.ports import OrderMessage

# The default pool of SQLAlchemy has 5 connections, and opens up to 10 more.
ORDERS = 15


class SlowMessenger:
    def __init__(self) -> None:
        self.waiting = 0
        self.all_are_waiting = asyncio.Event()
        self.may_continue = asyncio.Event()

    async def order_placed(self, message: OrderMessage) -> None:
        self.waiting += 1
        if self.waiting == ORDERS:
            self.all_are_waiting.set()
        await self.may_continue.wait()


async def test_waiting_for_emails_does_not_use_up_the_connections(
    app: FastAPI,
    client: AsyncClient,
    session: AsyncSession,
    log_in_as: Callable[[str], Awaitable[dict[str, str]]],
) -> None:
    app.state.order_messenger = messenger = SlowMessenger()
    # Each customer buys something else, so nobody waits for a locked row.
    variants = [
        ProductVariant(sku=f"SHIRT-{n}", name=f"Size {n}", price_minor=1999)
        for n in range(ORDERS)
    ]
    session.add(Product(name="Shirt", slug="shirt", variants=variants))
    await session.flush()
    session.add_all(StockItem(variant_id=v.id, on_hand=1) for v in variants)
    await session.commit()

    async with asyncio.TaskGroup() as orders:
        for n, variant in enumerate(variants):
            headers = await log_in_as(f"customer-{n}@example.com")
            item = {"variant_id": str(variant.id)}
            await client.post("/cart/items", json=item, headers=headers)
            orders.create_task(client.post("/orders", headers=headers))
        await messenger.all_are_waiting.wait()

        answer = None
        with suppress(TimeoutError):
            async with asyncio.timeout(1):
                answer = await client.get("/products")
        messenger.may_continue.set()

    assert answer is not None


async def test_a_busy_shop_says_so(app: FastAPI, client: AsyncClient) -> None:
    sessions = app.state.sessions
    async with AsyncExitStack() as stack:
        for _ in range(ORDERS):
            session = await stack.enter_async_context(sessions())
            await session.execute(text("SELECT 1"))

        response = await client.get("/products")

    assert response.status_code == 503
    assert response.headers["Retry-After"] == "5"
