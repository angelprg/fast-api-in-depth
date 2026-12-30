import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Category, Product, ProductVariant


@pytest.fixture(autouse=True)
async def products(session: AsyncSession) -> None:
    """Three products. The shirt has a cheap and an expensive variant."""
    clothes = Category(name="Clothes", slug="clothes")
    session.add(clothes)
    await session.flush()
    for name, category_id, prices in [
        ("Shirt", clothes.id, [1000, 5000]),
        ("Hat", clothes.id, [2500]),
        ("Mug", None, [900]),
    ]:
        variants = [
            ProductVariant(sku=f"{name.upper()}-{price}", name="-", price_minor=price)
            for price in prices
        ]
        session.add(
            Product(
                name=name,
                slug=name.lower(),
                category_id=category_id,
                variants=variants,
            )
        )
        await session.flush()
    await session.commit()


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", ["mug", "hat", "shirt"]),
        ("sort=oldest", ["shirt", "hat", "mug"]),
        ("sort=name", ["hat", "mug", "shirt"]),
        ("category=clothes", ["hat", "shirt"]),
        ("category=unknown", []),
        ("max_price=1000", ["mug", "shirt"]),
        ("min_price=2500", ["hat", "shirt"]),
        ("category=clothes&max_price=1000&sort=name", ["shirt"]),
        # The shirt costs 10 or 50 euros, so no variant of it is between 20 and 30.
        ("min_price=2000&max_price=3000", ["hat"]),
    ],
)
async def test_filters_and_sorting_can_be_combined(
    client: AsyncClient, query: str, expected: list[str]
) -> None:
    response = await client.get(f"/products?{query}")

    assert [p["slug"] for p in response.json()["items"]] == expected
    assert response.json()["total"] == len(expected)


@pytest.mark.parametrize(
    "query",
    ["sort=id;DROP TABLE products", "categroy=clothes", "min_price=2&max_price=1"],
)
async def test_a_query_that_makes_no_sense_is_rejected(
    client: AsyncClient, query: str
) -> None:
    response = await client.get(f"/products?{query}")

    assert response.status_code == 422
