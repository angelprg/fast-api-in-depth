from uuid import uuid7

import pytest
from httpx2 import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product, ProductVariant

SIZE_M = {"sku": "SHIRT-M", "name": "Size M", "price_minor": 1999}


@pytest.fixture
async def product_url(client: AsyncClient) -> str:
    data = {"name": "Red shirt", "slug": "red-shirt"}
    response = await client.post("/products", json=data)
    return f"/products/{response.json()['id']}"


async def test_a_product_lists_its_variants_by_sku(
    client: AsyncClient, product_url: str
) -> None:
    for sku in ["SHIRT-S", "SHIRT-M"]:
        response = await client.post(
            f"{product_url}/variants", json=SIZE_M | {"sku": sku}
        )
        assert response.status_code == 201

    variants = (await client.get(product_url)).json()["variants"]

    assert [v["sku"] for v in variants] == ["SHIRT-M", "SHIRT-S"]
    assert (variants[0]["price_minor"], variants[0]["currency"]) == (1999, "EUR")


async def test_a_sku_is_unique_across_all_products(
    client: AsyncClient, product_url: str
) -> None:
    await client.post(f"{product_url}/variants", json=SIZE_M)

    response = await client.post(f"{product_url}/variants", json=SIZE_M)

    assert response.status_code == 409


@pytest.mark.parametrize("price", [-1, 19.99, "1999"])
async def test_a_price_is_a_whole_number_of_cents(
    client: AsyncClient, product_url: str, price: object
) -> None:
    data = SIZE_M | {"price_minor": price}

    response = await client.post(f"{product_url}/variants", json=data)

    assert response.status_code == 422


async def test_a_variant_can_be_removed_from_its_own_product_only(
    client: AsyncClient, product_url: str
) -> None:
    created = await client.post(f"{product_url}/variants", json=SIZE_M)
    url = f"{product_url}/variants/{created.json()['id']}"

    unknown = await client.delete(f"{product_url}/variants/{uuid7()}")
    removed = await client.delete(url)

    assert (unknown.status_code, removed.status_code) == (404, 204)
    assert (await client.get(product_url)).json()["variants"] == []


async def test_deleting_a_product_deletes_its_variants(
    client: AsyncClient, product_url: str, session: AsyncSession
) -> None:
    await client.post(f"{product_url}/variants", json=SIZE_M)

    await client.delete(product_url)

    assert await session.scalar(select(func.count(ProductVariant.id))) == 0


async def test_the_database_itself_refuses_a_negative_price(
    session: AsyncSession,
) -> None:
    product = Product(name="Red shirt", slug="red-shirt")
    session.add(product)
    await session.flush()
    variants = await product.awaitable_attrs.variants
    variants.append(ProductVariant(sku="SHIRT-M", name="Size M", price_minor=-1))

    with pytest.raises(IntegrityError, match="price_not_negative"):
        await session.flush()
