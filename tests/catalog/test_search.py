import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product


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


STEP_28 = "Pattern search compares characters, not words. Step 28 fixes this."


@pytest.mark.xfail(strict=True, reason=STEP_28)
async def test_words_match_in_any_order_and_form(client: AsyncClient) -> None:
    assert await search(client, "wool coats") == ["coat"]


@pytest.mark.xfail(strict=True, reason=STEP_28)
async def test_a_match_in_the_name_comes_first(client: AsyncClient) -> None:
    # The coat is newer, but its description only mentions a shirt.
    assert await search(client, "blue shirt") == ["shirt", "coat"]
