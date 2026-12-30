from uuid import uuid7

import pytest
from httpx2 import AsyncClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product, ProductVariant
from shop.inventory.models import StockItem

pytestmark = pytest.mark.usefixtures("everybody_is_staff")


@pytest.fixture
async def shirt(session: AsyncSession) -> ProductVariant:
    variant = ProductVariant(sku="SHIRT-M", name="Size M", price_minor=1999)
    session.add(Product(name="Shirt", slug="shirt", variants=[variant]))
    await session.commit()
    return variant


async def test_the_staff_can_correct_the_count(
    client: AsyncClient, shirt: ProductVariant
) -> None:
    for count in [10, 7]:
        response = await client.put(f"/stock/{shirt.id}", json={"on_hand": count})
        assert response.status_code == 200

    assert response.json() == {
        "variant_id": str(shirt.id),
        "on_hand": 7,
        "reserved": 0,
        "available": 7,
    }


async def test_reserved_pieces_are_not_available(
    client: AsyncClient, session: AsyncSession, shirt: ProductVariant
) -> None:
    session.add(StockItem(variant_id=shirt.id, on_hand=10, reserved=4))
    await session.commit()
    never_counted = uuid7()

    response = await client.get(
        "/stock", params={"variant_id": [str(shirt.id), str(never_counted)]}
    )
    too_low = await client.put(f"/stock/{shirt.id}", json={"on_hand": 3})

    assert response.json() == [
        {"variant_id": str(shirt.id), "available": 6},
        {"variant_id": str(never_counted), "available": 0},
    ]
    assert too_low.status_code == 409


async def test_only_an_existing_variant_can_have_stock(client: AsyncClient) -> None:
    response = await client.put(f"/stock/{uuid7()}", json={"on_hand": 1})

    assert response.status_code == 404


async def test_the_database_refuses_to_reserve_too_much(
    session: AsyncSession, shirt: ProductVariant
) -> None:
    session.add(StockItem(variant_id=shirt.id, on_hand=1, reserved=2))

    with pytest.raises(IntegrityError, match="reserved_within_on_hand"):
        await session.flush()
