from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product


async def test_a_flush_writes_the_row_and_reads_generated_values(
    session: AsyncSession,
) -> None:
    product = Product(name="Red shirt", slug="red-shirt")
    session.add(product)
    await session.flush()

    assert product.description == ""
    # The time zone survives: PostgreSQL returns an aware datetime.
    assert product.created_at.utcoffset() == timedelta(0)


async def test_the_same_row_is_always_the_same_object(session: AsyncSession) -> None:
    product = Product(name="Red shirt", slug="red-shirt")
    session.add(product)
    await session.flush()

    found = await session.scalar(select(Product).where(Product.slug == "red-shirt"))

    assert found is product


async def test_the_database_refuses_a_second_product_with_the_same_slug(
    session: AsyncSession,
) -> None:
    session.add(Product(name="Red shirt", slug="red-shirt"))
    session.add(Product(name="Another", slug="red-shirt"))

    with pytest.raises(IntegrityError, match="uq_products_slug"):
        await session.flush()
