import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product


async def save_products(session: AsyncSession, *slugs: str) -> None:
    for slug in slugs:
        # Two of three products share a name, to test the order of equal names.
        name = "B" if slug in "ab" else "A"
        session.add(Product(name=name, slug=slug))
        await session.flush()
    await session.commit()


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("newest", [["e", "d"], ["c", "b"], ["a"]]),
        ("oldest", [["a", "b"], ["c", "d"], ["e"]]),
        ("name", [["c", "d"], ["e", "a"], ["b"]]),
    ],
)
async def test_following_the_cursor_visits_every_product_once(
    client: AsyncClient, session: AsyncSession, sort: str, expected: list[list[str]]
) -> None:
    await save_products(session, "a", "b", "c", "d", "e")
    params: dict[str, str | int] = {"sort": sort, "limit": 2}

    pages = []
    while True:
        page = (await client.get("/products", params=params)).json()
        pages.append([product["slug"] for product in page["items"]])
        if page["next_cursor"] is None:
            break
        params["cursor"] = page["next_cursor"]

    assert pages == expected


async def test_a_full_last_page_has_no_next_cursor(
    client: AsyncClient, session: AsyncSession
) -> None:
    await save_products(session, "a", "b")

    page = (await client.get("/products", params={"limit": 2})).json()

    assert (len(page["items"]), page["next_cursor"]) == (2, None)


async def test_a_new_product_does_not_move_the_next_page(
    client: AsyncClient, session: AsyncSession
) -> None:
    await save_products(session, "first", "second")
    page_1 = (await client.get("/products", params={"limit": 1})).json()

    await save_products(session, "third")
    params = {"limit": 1, "cursor": page_1["next_cursor"]}
    page_2 = (await client.get("/products", params=params)).json()

    assert page_1["items"][0]["slug"] == "second"
    assert page_2["items"][0]["slug"] == "first"


async def test_a_cursor_only_works_for_the_order_it_came_from(
    client: AsyncClient, session: AsyncSession
) -> None:
    await save_products(session, "a", "b")
    cursor = (await client.get("/products?limit=1")).json()["next_cursor"]

    for query in [{"cursor": cursor, "sort": "name"}, {"cursor": "made-up"}]:
        assert (await client.get("/products", params=query)).status_code == 400
