from uuid import UUID, uuid7

import pytest
from httpx2 import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import ProductVariant
from shop.media.formats import ImageFormat
from shop.media.models import ProductImage


async def save_images(
    session: AsyncSession, product_id: UUID, count: int
) -> list[UUID]:
    ids = [uuid7() for _ in range(count)]
    # The newest one first, so that the order of the rows cannot help.
    for image_id in reversed(ids):
        session.add(
            ProductImage(id=image_id, product_id=product_id, format=ImageFormat.PNG)
        )
        await session.flush()
    await session.commit()
    return ids


@pytest.mark.parametrize("path", ["/products", "/products/search?q=shirt"])
async def test_lists_contain_the_first_image(
    client: AsyncClient, session: AsyncSession, shirt: ProductVariant, path: str
) -> None:
    first, _ = await save_images(session, shirt.product_id, 2)

    [product] = (await client.get(path)).json()["items"]

    assert product["image_url"].endswith(f"/products/{shirt.product_id}/{first}")


async def test_a_product_without_images_says_so(
    client: AsyncClient, shirt: ProductVariant
) -> None:
    [product] = (await client.get("/products")).json()["items"]

    assert product["id"] == str(shirt.product_id)
    assert product["image_url"] is None
