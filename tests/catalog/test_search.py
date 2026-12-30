import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product

pytestmark = pytest.mark.usefixtures("everybody_is_staff")


@pytest.fixture(autouse=True)
async def products(session: AsyncSession) -> None:
    for name, slug, description in [
        ("Blue shirt", "shirt", "Light cotton for warm days."),
        ("Winter coat", "coat", "Made of wool. Goes well with a blue shirt."),
        ("Gift card", "card", "Worth 100% of its price."),
    ]:
        session.add(Product(name=name, slug=slug, description=description))
        await session.flush()
    await session.commit()


async def search(client: AsyncClient, text: str) -> list[str]:
    response = await client.get("/products/search", params={"q": text})
    assert response.status_code == 200
    return [product["slug"] for product in response.json()["items"]]


@pytest.mark.parametrize(
    ("text", "expected"),
    [("COTTON", ["shirt"]), ("unicorn", []), ("  coat ", ["coat"])],
)
async def test_search_finds_words_in_name_and_description(
    client: AsyncClient, text: str, expected: list[str]
) -> None:
    assert await search(client, text) == expected


async def test_wildcards_have_no_special_meaning(client: AsyncClient) -> None:
    assert await search(client, "__") == []


async def test_a_search_needs_at_least_two_characters(client: AsyncClient) -> None:
    response = await client.get("/products/search", params={"q": " a "})

    assert response.status_code == 422


async def test_words_match_in_any_order_and_form(client: AsyncClient) -> None:
    assert await search(client, "wool coats") == ["coat"]


async def test_a_match_in_the_name_comes_first(client: AsyncClient) -> None:
    # The coat is newer, but its description only mentions a shirt.
    assert await search(client, "blue shirt") == ["shirt", "coat"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('"blue shirt" -wool', ["shirt"]),
        ("cotton or wool", ["coat", "shirt"]),
        ("the", []),
        ("-- '); (((", []),
    ],
)
async def test_people_can_write_queries_like_in_a_search_engine(
    client: AsyncClient, text: str, expected: list[str]
) -> None:
    assert await search(client, text) == expected


async def test_a_changed_product_is_found_by_its_new_words(client: AsyncClient) -> None:
    product = (await client.get("/products/search?q=coat")).json()["items"][0]

    await client.patch(
        f"/products/{product['id']}",
        json={"name": "Parka"},
        headers={"If-Match": '"1"'},
    )

    assert await search(client, "parka") == ["coat"]
    assert await search(client, "coat") == []
