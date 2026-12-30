from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Category, Product, ProductVariant


async def save_products(session: AsyncSession, count: int) -> None:
    """Save products that each have a category of their own and two variants."""
    for number in range(count):
        category = Category(name=f"Category {number}", slug=f"category-{number}")
        session.add(category)
        await session.flush()
        session.add(
            Product(
                name=f"Product {number}",
                slug=f"product-{number}",
                category_id=category.id,
                variants=[
                    ProductVariant(sku=f"{number}-{size}", name=size, price_minor=1999)
                    for size in ["M", "S"]
                ],
            )
        )
    await session.commit()


async def test_the_number_of_queries_does_not_grow_with_the_list(
    client: AsyncClient, session: AsyncSession, queries: list[str]
) -> None:
    await save_products(session, 20)

    queries.clear()
    await client.get("/products", params={"limit": 2})
    for_two_products = len(queries)

    queries.clear()
    await client.get("/products", params={"limit": 20})
    for_twenty_products = len(queries)

    assert for_twenty_products == for_two_products
