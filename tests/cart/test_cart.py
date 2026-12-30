from collections.abc import Awaitable, Callable
from uuid import uuid7

import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product, ProductVariant
from shop.inventory.models import StockItem


@pytest.fixture
async def shirt(session: AsyncSession) -> ProductVariant:
    variant = ProductVariant(sku="SHIRT-M", name="Size M", price_minor=1999)
    session.add(Product(name="Shirt", slug="shirt", variants=[variant]))
    await session.flush()
    session.add(StockItem(variant_id=variant.id, on_hand=2))
    await session.commit()
    return variant


async def test_adding_the_same_variant_twice_adds_up(
    client: AsyncClient, customer: dict[str, str], shirt: ProductVariant
) -> None:
    item = {"variant_id": str(shirt.id), "quantity": 2}
    await client.post("/cart/items", json=item, headers=customer)
    response = await client.post("/cart/items", json=item, headers=customer)

    assert response.json() == {
        "lines": [
            {
                "variant_id": str(shirt.id),
                "sku": "SHIRT-M",
                "name": "Shirt, Size M",
                "unit_price_minor": 1999,
                "quantity": 4,
                "total_minor": 7996,
                "available": 2,
            }
        ],
        "total_minor": 7996,
        "currency": "EUR",
    }


async def test_a_quantity_can_be_replaced_and_removed(
    client: AsyncClient, customer: dict[str, str], shirt: ProductVariant
) -> None:
    url = f"/cart/items/{shirt.id}"
    # PUT also creates the line.
    for quantity in [5, 3]:
        response = await client.put(url, json={"quantity": quantity}, headers=customer)
    assert response.json()["lines"][0]["quantity"] == 3

    emptied = await client.delete(url, headers=customer)

    assert emptied.json()["lines"] == []


async def test_the_cart_shows_the_current_price(
    client: AsyncClient,
    session: AsyncSession,
    customer: dict[str, str],
    shirt: ProductVariant,
) -> None:
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    shirt.price_minor = 999
    await session.commit()

    cart = (await client.get("/cart", headers=customer)).json()

    assert cart["total_minor"] == 999


async def test_customers_have_separate_carts(
    client: AsyncClient,
    customer: dict[str, str],
    log_in_as: Callable[[str], Awaitable[dict[str, str]]],
    shirt: ProductVariant,
) -> None:
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    bob = await log_in_as("bob@example.com")

    assert (await client.get("/cart", headers=bob)).json()["lines"] == []


async def test_impossible_items_are_refused(
    client: AsyncClient, customer: dict[str, str], shirt: ProductVariant
) -> None:
    item = {"variant_id": str(shirt.id), "quantity": 60}
    unknown = item | {"variant_id": str(uuid7())}

    first = await client.post("/cart/items", json=item, headers=customer)
    # 60 is a valid number, but 120 is not.
    second = await client.post("/cart/items", json=item, headers=customer)
    missing = await client.post("/cart/items", json=unknown, headers=customer)

    statuses = (first.status_code, second.status_code, missing.status_code)
    assert statuses == (200, 400, 404)
