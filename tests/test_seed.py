from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncConnection

from shop.seed import seed


async def test_the_api_can_show_seeded_products(
    client: AsyncClient, connection: AsyncConnection
) -> None:
    await seed(connection, products=120)

    page = (
        await client.get("/products", params={"category": "seed-50", "limit": 100})
    ).json()

    assert len(page["items"]) == 100
    assert len(page["items"][0]["variants"]) == 2
