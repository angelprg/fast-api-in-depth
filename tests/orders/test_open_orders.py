from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import ProductVariant
from shop.inventory.models import StockItem
from shop.orders import service
from shop.orders.unit_of_work import UnitOfWork


async def test_a_customer_cannot_reserve_the_whole_shop(
    client: AsyncClient,
    session: AsyncSession,
    customer: dict[str, str],
    shirt: ProductVariant,
) -> None:
    (await session.get_one(StockItem, shirt.id)).on_hand = 10
    await session.commit()

    async def order() -> int:
        item = {"variant_id": str(shirt.id)}
        await client.post("/cart/items", json=item, headers=customer)
        return (await client.post("/orders", headers=customer)).status_code

    assert [await order() for _ in range(4)] == [201, 201, 201, 409]

    # As soon as the store has decided about one, there is room again.
    [oldest] = (await client.get("/orders", headers=customer)).json()[2:]
    await service.confirm_order(UnitOfWork(session), oldest["id"])
    await session.commit()

    assert await order() == 201
