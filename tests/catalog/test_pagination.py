from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product


async def save_products(session: AsyncSession, *slugs: str) -> None:
    for slug in slugs:
        session.add(Product(name="Same name", slug=slug))
        await session.flush()
    await session.commit()


async def slugs_on_page(client: AsyncClient, limit: int, offset: int) -> list[str]:
    params: dict[str, str | int] = {"sort": "name", "limit": limit, "offset": offset}
    response = await client.get("/products", params=params)
    return [product["slug"] for product in response.json()["items"]]


async def test_the_pages_together_contain_every_product_once(
    client: AsyncClient, session: AsyncSession
) -> None:
    await save_products(session, "a", "b", "c", "d", "e")

    pages = [await slugs_on_page(client, limit=2, offset=n) for n in (0, 2, 4)]

    assert pages == [["a", "b"], ["c", "d"], ["e"]]


async def test_a_page_after_the_end_is_empty_and_still_knows_the_total(
    client: AsyncClient, session: AsyncSession
) -> None:
    await save_products(session, "a", "b")

    response = await client.get("/products", params={"offset": 10})

    assert response.json() == {"items": [], "total": 2, "limit": 20, "offset": 10}


async def test_a_new_product_moves_the_others_to_later_pages(
    client: AsyncClient, session: AsyncSession
) -> None:
    """A known weakness of offsets, written down on purpose. Step 26 removes it."""
    await save_products(session, "first", "second")
    page_1 = (await client.get("/products", params={"limit": 1})).json()["items"]

    await save_products(session, "third")
    params = {"limit": 1, "offset": 1}
    page_2 = (await client.get("/products", params=params)).json()["items"]

    # The client sees the second product twice.
    assert page_1[0]["slug"] == page_2[0]["slug"] == "second"
