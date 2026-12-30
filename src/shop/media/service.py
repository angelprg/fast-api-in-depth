from collections.abc import Sequence
from uuid import UUID, uuid7

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.public import ensure_product_exists
from shop.media.errors import (
    ImageNotFoundError,
    NotAnImageError,
    NothingUploadedError,
)
from shop.media.formats import ImageFormat, detect_format
from shop.media.models import ProductImage, image_key
from shop.media.ports import ImageStorage, UploadForm


async def permit_upload(
    session: AsyncSession,
    storage: ImageStorage,
    product_id: UUID,
    image_format: ImageFormat,
) -> tuple[UUID, UploadForm]:
    """Return the id of a future image, and the permission to upload its file."""
    await ensure_product_exists(session, product_id)
    image_id = uuid7()
    key = image_key(product_id, image_id)
    return image_id, await storage.permit_upload(key, image_format)


async def add_image(
    session: AsyncSession, storage: ImageStorage, product_id: UUID, image_id: UUID
) -> ProductImage:
    """Show an uploaded file as an image of the product. Repeating this is harmless."""
    known = await session.get(ProductImage, image_id)
    if known is not None and known.product_id == product_id:
        return known
    await ensure_product_exists(session, product_id)
    # Returns the connection to the pool while we wait for the storage.
    await session.commit()
    key = image_key(product_id, image_id)
    start = await storage.first_bytes(key)
    if start is None:
        raise NothingUploadedError
    image_format = detect_format(start)
    if image_format is None:
        await storage.delete(key)
        raise NotAnImageError
    image = ProductImage(id=image_id, product_id=product_id, format=image_format)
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
