from collections.abc import Awaitable, Callable
from uuid import UUID

import pytest
from conftest import FakeMessenger
from httpx2 import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product, ProductVariant
from shop.inventory.models import StockItem
from shop.values import Money


@pytest.fixture
def order(
    client: AsyncClient, customer: dict[str, str]
) -> Callable[[dict[UUID, int]], Awaitable[Response]]:
    """Puts the given quantities into the cart and places the order."""

    async def place(quantities: dict[UUID, int]) -> Response:
        for variant_id, quantity in quantities.items():
            url = f"/cart/items/{variant_id}"
            await client.put(url, json={"quantity": quantity}, headers=customer)
        return await client.post("/orders", headers=customer)

    return place


type PlaceOrder = Callable[[dict[UUID, int]], Awaitable[Response]]


async def test_an_order_reserves_stock_and_empties_the_cart(
    client: AsyncClient,
    session: AsyncSession,
    customer: dict[str, str],
    shirt: ProductVariant,
    order: PlaceOrder,
) -> None:
    response = await order({shirt.id: 2})

    assert response.status_code == 201
    placed = response.json()
    assert (placed["total_minor"], len(placed["lines"])) == (3998, 1)
    stock = await session.get_one(StockItem, shirt.id, populate_existing=True)
    assert (stock.on_hand, stock.reserved, stock.available) == (2, 2, 0)
    assert (await client.get("/cart", headers=customer)).json()["lines"] == []
    assert (await client.get("/orders", headers=customer)).json() == [placed]


async def test_an_order_that_fails_changes_nothing(
    client: AsyncClient,
    session: AsyncSession,
    customer: dict[str, str],
    shirt: ProductVariant,
    order: PlaceOrder,
) -> None:
    # The shirt can be reserved, and only then does the hat turn out to be missing.
    hat = ProductVariant(sku="HAT", name="One size", price_minor=900)
    session.add(Product(name="Hat", slug="hat", variants=[hat]))
    await session.commit()

    response = await order({shirt.id: 1, hat.id: 1})

    assert response.status_code == 409
    assert str(hat.id) in response.json()["detail"]
    stock = await session.get_one(StockItem, shirt.id, populate_existing=True)
    assert stock.reserved == 0
    assert len((await client.get("/cart", headers=customer)).json()["lines"]) == 2
    assert (await client.get("/orders", headers=customer)).json() == []


async def test_an_order_keeps_its_price(
    client: AsyncClient,
    session: AsyncSession,
    customer: dict[str, str],
    shirt: ProductVariant,
    order: PlaceOrder,
) -> None:
    url = f"/orders/{(await order({shirt.id: 1})).json()['id']}"
    shirt.price_minor = 2999
    await session.commit()

    assert (await client.get(url, headers=customer)).json()["total_minor"] == 1999


async def test_an_order_outlives_the_product(
    client: AsyncClient,
    session: AsyncSession,
    customer: dict[str, str],
    shirt: ProductVariant,
    order: PlaceOrder,
) -> None:
    url = f"/orders/{(await order({shirt.id: 1})).json()['id']}"
    await session.delete(await session.get_one(Product, shirt.product_id))
    await session.commit()

    lines = (await client.get(url, headers=customer)).json()["lines"]

    assert [line["name"] for line in lines] == ["Shirt, Size M"]


async def test_an_empty_cart_cannot_be_ordered(order: PlaceOrder) -> None:
    assert (await order({})).status_code == 409


async def test_nobody_can_read_the_orders_of_others(
    client: AsyncClient,
    customer: dict[str, str],
    log_in_as: Callable[[str], Awaitable[dict[str, str]]],
    shirt: ProductVariant,
    order: PlaceOrder,
) -> None:
    url = f"/orders/{(await order({shirt.id: 1})).json()['id']}"
    bob = await log_in_as("bob@example.com")

    assert (await client.get(url, headers=bob)).status_code == 404
    assert (await client.get("/orders", headers=bob)).json() == []


async def test_the_store_hears_about_an_order(
    messenger: FakeMessenger, shirt: ProductVariant, order: PlaceOrder
) -> None:
    placed = (await order({shirt.id: 2})).json()

    [message] = messenger.messages
    assert str(message.order_id) == placed["id"]
    assert message.customer_email == "ana@example.com"
    assert message.total == Money(3998)


async def test_an_order_counts_even_if_the_store_cannot_be_told(
    client: AsyncClient,
    customer: dict[str, str],
    messenger: FakeMessenger,
    shirt: ProductVariant,
    order: PlaceOrder,
    caplog: pytest.LogCaptureFixture,
) -> None:
    messenger.is_broken = True

    placed = await order({shirt.id: 1})

    assert placed.status_code == 201
    assert (await client.get("/orders", headers=customer)).json() == [placed.json()]
    assert f"Nobody was told about order {placed.json()['id']}" in caplog.text
