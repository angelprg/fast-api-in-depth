from typing import Annotated, Protocol

from fastapi import Depends, Request

from shop.media.formats import ImageFormat


class ImageStorage(Protocol):
    """What this module needs from a storage for files, whatever it is."""

    async def save(self, key: str, data: bytes, image_format: ImageFormat) -> None: ...

    async def delete(self, key: str) -> None: ...

    def url(self, key: str) -> str:
        """Where everybody can load the image."""


def get_image_storage(request: Request) -> ImageStorage:
    storage: ImageStorage = request.app.state.image_storage
    return storage


ImageStorageDep = Annotated[ImageStorage, Depends(get_image_storage)]
