from uuid import uuid7

import pytest
from httpx2 import AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import MissingGreenlet
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Category, Product


async def create_category(client: AsyncClient, slug: str) -> str:
    data = {"name": slug.title(), "slug": slug}
    response = await client.post("/categories", json=data)
    assert response.status_code == 201
    category_id: str = response.json()["id"]
    return category_id


async def create_product(client: AsyncClient, category_id: str | None) -> str:
    data = {"name": "Red shirt", "slug": "red-shirt", "category_id": category_id}
    response = await client.post("/products", json=data)
    assert response.status_code == 201
    product_id: str = response.json()["id"]
    return product_id


async def test_categories_are_listed_by_name(client: AsyncClient) -> None:
    await create_category(client, "shoes")
    await create_category(client, "hats")

    response = await client.get("/categories")

    assert [c["slug"] for c in response.json()] == ["hats", "shoes"]


async def test_a_product_shows_its_category(client: AsyncClient) -> None:
    category_id = await create_category(client, "shirts")
    product_id = await create_product(client, category_id)

    product = (await client.get(f"/products/{product_id}")).json()

    assert product["category"] == {
        "id": category_id,
        "name": "Shirts",
        "slug": "shirts",
    }


async def test_a_product_can_move_to_and_leave_a_category(client: AsyncClient) -> None:
    url = f"/products/{await create_product(client, None)}"
    category_id = await create_category(client, "shirts")

    moved = await client.patch(url, json={"category_id": category_id})
    removed = await client.patch(url, json={"category_id": None})

    assert moved.json()["category"]["slug"] == "shirts"
    assert removed.json()["category"] is None


async def test_a_product_cannot_use_an_unknown_category(client: AsyncClient) -> None:
    data = {"name": "Red shirt", "slug": "red-shirt", "category_id": str(uuid7())}

    response = await client.post("/products", json=data)

    assert response.status_code == 400


async def test_only_an_empty_category_can_be_deleted(client: AsyncClient) -> None:
    category_id = await create_category(client, "shirts")
    product_id = await create_product(client, category_id)

    refused = await client.delete(f"/categories/{category_id}")
    await client.delete(f"/products/{product_id}")
    accepted = await client.delete(f"/categories/{category_id}")

    assert (refused.status_code, accepted.status_code) == (409, 204)


async def test_reading_a_related_object_without_await_fails(
    session: AsyncSession,
) -> None:
    category = Category(name="Shirts", slug="shirts")
    session.add(category)
    await session.flush()
    session.add(Product(name="Red shirt", slug="red-shirt", category_id=category.id))
    await session.flush()
    # Forget all objects. Otherwise the category is found in memory, without a query.
    session.expunge_all()
    product = (await session.scalars(select(Product))).one()

    with pytest.raises(MissingGreenlet):
        _ = product.category
    loaded = await product.awaitable_attrs.category
    assert loaded is not None
    assert loaded.slug == "shirts"
