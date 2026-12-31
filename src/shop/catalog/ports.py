from collections.abc import Collection
from typing import Annotated, Protocol
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession


class ProductImages(Protocol):
    """What the catalog wants to know about images, whoever takes care of them."""

    async def first_urls(
        self, session: AsyncSession, product_ids: Collection[UUID]
    ) -> dict[UUID, str]:
        """Where the first images are. Products without images are missing."""


def get_product_images(request: Request) -> ProductImages:
    images: ProductImages = request.app.state.product_images
    return images


ProductImagesDep = Annotated[ProductImages, Depends(get_product_images)]
