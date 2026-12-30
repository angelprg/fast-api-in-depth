from datetime import timedelta
from uuid import uuid7

import pytest
from httpx2 import AsyncClient
from pydantic import RedisDsn
from redis.asyncio import Redis

from shop.catalog.models import ProductVariant
from shop.config import Settings

pytestmark = pytest.mark.usefixtures("everybody_is_staff")


@pytest.fixture
def settings(settings: Settings) -> Settings:
    """Replaces the fixture with the same name, and uses what the original returns."""
    return settings.model_copy(update={"product_cache_duration": timedelta(minutes=1)})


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
        # Nothing listens on port 1.
        nowhere = RedisDsn("redis://127.0.0.1:1/0")
        return settings.model_copy(update={"cache_url": nowhere})

    async def test_the_shop_still_works(self, client: AsyncClient, url: str) -> None:
        assert (await client.get(url)).json()["name"] == "Shirt"


@pytest.mark.xfail(reason="Nobody tells the cache about changes. See step 78.")
async def test_a_change_is_visible_at_once(client: AsyncClient, url: str) -> None:
    page = await client.get(url)
    changed = await client.patch(
        url, json={"name": "Blue shirt"}, headers={"If-Match": page.headers["ETag"]}
    )
    assert changed.status_code == 200

    assert (await client.get(url)).json()["name"] == "Blue shirt"
