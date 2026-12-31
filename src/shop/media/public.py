"""What other modules may use. Everything else in this package is private."""

from collections.abc import Collection
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from shop.media.models import ProductImage
from shop.media.ports import ImageStorage


class FirstImages:
    """An adapter for the port `ProductImages` of the catalog."""

    def __init__(self, storage: ImageStorage) -> None:
        self.storage = storage

    async def first_urls(
        self, session: AsyncSession, product_ids: Collection[UUID]
    ) -> dict[UUID, str]:
        # DISTINCT ON keeps the first row for each product, in the order given below.
        query = (
            select(ProductImage)
            .where(ProductImage.product_id.in_(product_ids))
            .ext(distinct_on(ProductImage.product_id))
            .order_by(ProductImage.product_id, ProductImage.id)
        )
        images = await session.scalars(query)
        return {image.product_id: self.storage.url(image.key) for image in images}
