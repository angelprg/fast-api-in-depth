import asyncio

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import ProductVariant
from shop.inventory.models import StockItem
from shop.orders.ports import OrderMessage


class StuckMessenger:
    def __init__(self) -> None:
        self.is_waiting = asyncio.Event()

    async def order_placed(self, message: OrderMessage) -> None:
        self.is_waiting.set()
        # Waits for something that never happens.
        await asyncio.Event().wait()


async def test_a_cancelled_order_is_never_half_finished(
    app: FastAPI,
    client: AsyncClient,
    session: AsyncSession,
    customer: dict[str, str],
    shirt: ProductVariant,
) -> None:
    app.state.order_messenger = messenger = StuckMessenger()
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)

    # The test client calls the app directly, so cancelling the one cancels the other.
    # At this point the order is saved, and only the news about it is missing.
    order = asyncio.create_task(client.post("/orders", headers=customer))
    await messenger.is_waiting.wait()
    order.cancel()
    with pytest.raises(asyncio.CancelledError):
        await order

    stock = await session.get_one(StockItem, shirt.id, populate_existing=True)
    assert stock.reserved == 1
    assert len((await client.get("/orders", headers=customer)).json()) == 1
    cart = (await client.get("/cart", headers=customer)).json()
    assert cart["lines"] == []
