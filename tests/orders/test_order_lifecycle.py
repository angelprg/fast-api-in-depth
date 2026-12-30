import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product, ProductVariant
from shop.inventory.models import StockItem

pytestmark = pytest.mark.usefixtures("everybody_is_staff")


@pytest.fixture
async def order_url(
    client: AsyncClient, customer: dict[str, str], shirt: ProductVariant
) -> str:
    """An order for one of the two shirts."""
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    order = (await client.post("/orders", headers=customer)).json()
    assert order["status"] == "pending"
    return f"/orders/{order['id']}"


@pytest.mark.parametrize(
    ("action", "status", "on_hand"),
    [("confirm", "confirmed", 1), ("cancel", "cancelled", 2)],
)
async def test_the_decision_of_the_store_moves_the_stock(
    client: AsyncClient,
    session: AsyncSession,
    shirt: ProductVariant,
    order_url: str,
    action: str,
    status: str,
    on_hand: int,
) -> None:
    response = await client.post(f"{order_url}/{action}")

    assert response.json()["status"] == status
    stock = await session.get_one(StockItem, shirt.id)
    assert (stock.on_hand, stock.reserved) == (on_hand, 0)


@pytest.mark.parametrize("first", ["confirm", "cancel"])
@pytest.mark.parametrize("second", ["confirm", "cancel"])
async def test_a_decision_is_final(
    client: AsyncClient,
    session: AsyncSession,
    shirt: ProductVariant,
    order_url: str,
    first: str,
    second: str,
) -> None:
    await client.post(f"{order_url}/{first}")
    before = (await session.get_one(StockItem, shirt.id)).available

    response = await client.post(f"{order_url}/{second}")

    assert response.status_code == 409
    after = await session.get_one(StockItem, shirt.id, populate_existing=True)
    assert after.available == before


async def test_an_order_can_be_cancelled_after_its_product_was_deleted(
    client: AsyncClient, session: AsyncSession, shirt: ProductVariant, order_url: str
) -> None:
    await session.delete(await session.get_one(Product, shirt.product_id))
    await session.commit()

    assert (await client.post(f"{order_url}/cancel")).status_code == 200
