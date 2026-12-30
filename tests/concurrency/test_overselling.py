import asyncio
from datetime import timedelta
from uuid import UUID

from fastapi import FastAPI
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from concurrency.waiting import until_somebody_waits_for_a_lock
from shop.catalog.models import ProductVariant
from shop.inventory.models import StockItem
from shop.inventory.public import reserve_stock
from shop.orders import service
from shop.orders.expiry import cancel_expired_orders
from shop.orders.unit_of_work import UnitOfWork
from shop.users.dependencies import require_staff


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


async def test_an_order_cannot_be_confirmed_and_cancelled(
    app: FastAPI,
    client: AsyncClient,
    session: AsyncSession,
    engine: AsyncEngine,
    customer: dict[str, str],
    shirt: ProductVariant,
) -> None:
    app.dependency_overrides[require_staff] = lambda: None
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    order_id = (await client.post("/orders", headers=customer)).json()["id"]

    await service.confirm_order(UnitOfWork(session), UUID(order_id))
    cancel = asyncio.create_task(client.post(f"/orders/{order_id}/cancel"))
    await until_somebody_waits_for_a_lock(engine)
    await session.commit()

    assert (await cancel).status_code == 409
    stock = await session.get_one(StockItem, shirt.id, populate_existing=True)
    assert (stock.on_hand, stock.reserved) == (1, 0)


async def test_an_order_cannot_be_confirmed_and_expire(
    app: FastAPI,
    client: AsyncClient,
    session: AsyncSession,
    engine: AsyncEngine,
    customer: dict[str, str],
    shirt: ProductVariant,
) -> None:
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    order_id = (await client.post("/orders", headers=customer)).json()["id"]

    # The store confirms at the last moment, and has not committed yet.
    uow = UnitOfWork(session)
    await service.confirm_order(uow, UUID(order_id))
    expiry = asyncio.create_task(
        cancel_expired_orders(app.state.sessions, lifetime=timedelta(0))
    )
    await until_somebody_waits_for_a_lock(engine)
    await uow.commit()

    assert await expiry == 0
    order = (await client.get(f"/orders/{order_id}", headers=customer)).json()
    assert order["status"] == "confirmed"
    stock = await session.get_one(StockItem, shirt.id, populate_existing=True)
    assert (stock.on_hand, stock.reserved) == (1, 0)
