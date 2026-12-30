from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.public import ensure_product_exists
from shop.media.errors import ImageNotFoundError, ImageTooLargeError, NotAnImageError
from shop.media.formats import detect_format
from shop.media.models import ProductImage
from shop.media.ports import ImageStorage

MAX_BYTES = 5 * 1024 * 1024


async def add_image(
    session: AsyncSession, storage: ImageStorage, product_id: UUID, data: bytes
) -> ProductImage:
    if len(data) > MAX_BYTES:
        raise ImageTooLargeError(MAX_BYTES)
    image_format = detect_format(data)
    if image_format is None:
        raise NotAnImageError
    await ensure_product_exists(session, product_id)
    # Returns the connection to the pool, because the upload may take a while.
    await session.commit()
    image = ProductImage(product_id=product_id, format=image_format)
    # First the file, then the row. If something fails in between, there is a file that
    # nobody knows about, which is better than an image that cannot be shown.
    await storage.save(image.key, data, image_format)
    session.add(image)
    await session.commit()
    return image


async def list_images(
    session: AsyncSession, product_id: UUID
) -> Sequence[ProductImage]:
    await ensure_product_exists(session, product_id)
    query = (
        select(ProductImage)
        .where(ProductImage.product_id == product_id)
        .order_by(ProductImage.id)
    )
    return (await session.scalars(query)).all()


async def delete_image(
    session: AsyncSession, storage: ImageStorage, product_id: UUID, image_id: UUID
) -> None:
    image = await session.get(ProductImage, image_id)
    if image is None or image.product_id != product_id:
        raise ImageNotFoundError(image_id)
    # The other way round, for the same reason: first the row, then the file.
    await session.delete(image)
    await session.commit()
    await storage.delete(image.key)
