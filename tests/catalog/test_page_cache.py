import asyncio
from uuid import uuid7

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient, Response
from pydantic import RedisDsn
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.dependencies import etag
from shop.catalog.models import Product, ProductVariant
from shop.catalog.service import get_product
from shop.config import Settings

pytestmark = pytest.mark.usefixtures("everybody_is_staff")


@pytest.fixture
def url(shirt: ProductVariant) -> str:
    return f"/products/{shirt.product_id}"


async def test_the_second_visitor_needs_no_query(
    client: AsyncClient, url: str, queries: list[str]
) -> None:
    first = await client.get(url)
    queries.clear()

    second = await client.get(url)

    assert queries == []
    assert second.content == first.content
    assert second.headers["ETag"] == first.headers["ETag"]
    assert second.headers["Content-Type"] == "application/json"


async def test_a_page_disappears_after_a_while(
    client: AsyncClient, url: str, redis: Redis
) -> None:
    await client.get(url)

    [key] = await redis.keys("product-page:*")

    assert 0 < await redis.ttl(key) <= 60


async def test_missing_products_are_not_saved(
    client: AsyncClient, redis: Redis
) -> None:
    response = await client.get(f"/products/{uuid7()}")

    assert response.status_code == 404
    assert await redis.keys("product-page:*") == []


class TestWithoutRedis:
    @pytest.fixture
    def settings(self, settings: Settings) -> Settings:
        """Replaces the fixture with the same name, and uses what that one returns."""
        # Nothing listens on port 1.
        nowhere = RedisDsn("redis://127.0.0.1:1/0")
        return settings.model_copy(update={"cache_url": nowhere})

    async def test_the_shop_still_works(self, client: AsyncClient, url: str) -> None:
        assert (await client.get(url)).json()["name"] == "Shirt"


async def test_every_change_is_visible_at_once(
    client: AsyncClient, url: str, shirt: ProductVariant
) -> None:
    async def page() -> Response:
        return await client.get(url)

    version = {"If-Match": (await page()).headers["ETag"]}
    await client.patch(url, json={"name": "Blue shirt"}, headers=version)
    assert (await page()).json()["name"] == "Blue shirt"

    large = {"sku": "SHIRT-L", "name": "Size L", "price_minor": 2099}
    await client.post(f"{url}/variants", json=large)
    assert len((await page()).json()["variants"]) == 2

    await client.delete(f"{url}/variants/{shirt.id}")
    assert [v["sku"] for v in (await page()).json()["variants"]] == ["SHIRT-L"]

    await client.delete(url)
    assert (await page()).status_code == 404


@pytest.mark.parametrize("change", ["update", "delete"])
async def test_a_slow_visitor_cannot_bring_back_the_old_page(
    app: FastAPI,
    client: AsyncClient,
    session: AsyncSession,
    url: str,
    shirt: ProductVariant,
    change: str,
) -> None:
    async def load_slowly() -> Product:
        product = await get_product(session, shirt.product_id)
        # The change happens after this visitor has read, and before the page is saved.
        if change == "delete":
            await client.delete(url)
        else:
            version = {"If-Match": etag(product)}
            await client.patch(url, json={"name": "Blue shirt"}, headers=version)
        return product

    await app.state.page_cache.get(shirt.product_id, load_slowly)

    response = await client.get(url)
    if change == "delete":
        assert response.status_code == 404
    else:
        assert response.json()["name"] == "Blue shirt"


async def test_many_visitors_need_the_database_only_once(
    app: FastAPI, session: AsyncSession, shirt: ProductVariant
) -> None:
    loaded = 0

    async def load() -> Product:
        nonlocal loaded
        loaded += 1
        return await get_product(session, shirt.product_id)

    async with asyncio.TaskGroup() as group:
        for _ in range(50):
            group.create_task(app.state.page_cache.get(shirt.product_id, load))

    assert loaded == 1
