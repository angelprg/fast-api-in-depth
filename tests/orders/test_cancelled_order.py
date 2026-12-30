import asyncio

import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import ProductVariant
from shop.inventory.models import StockItem
from shop.orders.unit_of_work import UnitOfWork


async def test_a_cancelled_order_is_never_half_finished(
    client: AsyncClient,
    session: AsyncSession,
    customer: dict[str, str],
    shirt: ProductVariant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    is_waiting = asyncio.Event()

    async def wait_forever(uow: UnitOfWork) -> None:
        is_waiting.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(UnitOfWork, "commit", wait_forever)
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)

    # The test client calls the app directly, so cancelling the one cancels the other.
    # At this point everything is prepared, and only the commit is missing.
    order = asyncio.create_task(client.post("/orders", headers=customer))
    await is_waiting.wait()
    order.cancel()
    with pytest.raises(asyncio.CancelledError):
        await order

    stock = await session.get_one(StockItem, shirt.id, populate_existing=True)
    assert stock.reserved == 0
    assert (await client.get("/orders", headers=customer)).json() == []
    cart = (await client.get("/cart", headers=customer)).json()
    assert len(cart["lines"]) == 1
