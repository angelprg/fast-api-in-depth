from datetime import timedelta
from functools import partial

from conftest import session_on
from httpx2 import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from shop.catalog.models import ProductVariant
from shop.inventory.models import StockItem
from shop.orders.expiry import cancel_expired_orders


async def test_only_old_orders_expire(
    client: AsyncClient,
    connection: AsyncConnection,
    session: AsyncSession,
    customer: dict[str, str],
    shirt: ProductVariant,
) -> None:
    order_ids = []
    for _ in range(2):
        item = {"variant_id": str(shirt.id)}
        await client.post("/cart/items", json=item, headers=customer)
        order_ids.append((await client.post("/orders", headers=customer)).json()["id"])
    await session.execute(
        text("UPDATE orders SET created_at = now() - interval '3 days' WHERE id = :id"),
        {"id": order_ids[0]},
    )
    await session.commit()

    sessions = partial(session_on, connection)
    assert await cancel_expired_orders(sessions, timedelta(days=2)) == 1

    orders = (await client.get("/orders", headers=customer)).json()
    assert {order["id"]: order["status"] for order in orders} == {
        order_ids[0]: "cancelled",
        order_ids[1]: "pending",
    }
    stock = await session.get_one(StockItem, shirt.id, populate_existing=True)
    assert stock.reserved == 1
