import asyncio

import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from concurrency.waiting import until_somebody_waits_for_a_lock
from shop.catalog.models import ProductVariant
from shop.inventory.models import StockItem
from shop.inventory.public import reserve_stock


@pytest.mark.xfail(strict=True, reason="Both see the same stock. Step 49 fixes this.")
async def test_two_customers_cannot_buy_the_same_pieces(
    client: AsyncClient,
    session: AsyncSession,
    engine: AsyncEngine,
    customer: dict[str, str],
    shirt: ProductVariant,
) -> None:
    item = {"variant_id": str(shirt.id), "quantity": 2}
    await client.post("/cart/items", json=item, headers=customer)

    # Somebody else is ordering both shirts. Their transaction is not finished yet.
    await reserve_stock(session, {shirt.id: 2})
    # Now our customer orders them, too, and has to wait for the first transaction.
    order = asyncio.create_task(client.post("/orders", headers=customer))
    await until_somebody_waits_for_a_lock(engine)
    await session.commit()

    assert (await order).status_code == 409
    stock = await session.get_one(StockItem, shirt.id, populate_existing=True)
    assert stock.reserved == 2
