import asyncio
from uuid import UUID

from fastapi import FastAPI
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from concurrency.waiting import until_somebody_waits_for_a_lock
from shop.catalog.models import ProductVariant
from shop.inventory.models import StockItem
from shop.orders import service
from shop.orders.unit_of_work import UnitOfWork

# The default of the setting `max_open_orders`.
LIMIT = 3


async def test_two_simultaneous_orders_respect_the_limit(
    app: FastAPI,
    client: AsyncClient,
    session: AsyncSession,
    engine: AsyncEngine,
    customer: dict[str, str],
    shirt: ProductVariant,
) -> None:
    (await session.get_one(StockItem, shirt.id)).on_hand = 10
    await session.commit()
    item = {"variant_id": str(shirt.id)}
    for _ in range(LIMIT - 1):
        await client.post("/cart/items", json=item, headers=customer)
        await client.post("/orders", headers=customer)

    # There is room for one more. The customer sends two, from two devices.
    await client.post("/cart/items", json=item, headers=customer)
    user = (await client.get("/users/me", headers=customer)).json()
    async with app.state.serializable_sessions() as first:
        await service.place_order(UnitOfWork(first), UUID(user["id"]), LIMIT)
        second = asyncio.create_task(client.post("/orders", headers=customer))
        await until_somebody_waits_for_a_lock(engine)
        await first.commit()

    assert (await second).status_code == 409
