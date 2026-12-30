from dataclasses import dataclass
from typing import Annotated, Protocol

from fastapi import Depends, Request

from shop.media.formats import ImageFormat


@dataclass(frozen=True, slots=True)
class UploadForm:
    """What a browser has to send, and where: these fields first, then the file."""

    url: str
    fields: dict[str, str]


class ImageStorage(Protocol):
    """What this module needs from a storage for files, whatever it is."""

    async def permit_upload(self, key: str, image_format: ImageFormat) -> UploadForm:
        """Allow whoever has the result to save one file under this key."""

    async def first_bytes(self, key: str) -> bytes | None:
        """Enough to recognize the format, or `None` if there is no such file."""

    async def delete(self, key: str) -> None: ...

    def url(self, key: str) -> str:
        """Where everybody can load the image."""


def get_image_storage(request: Request) -> ImageStorage:
    storage: ImageStorage = request.app.state.image_storage
    return storage


ImageStorageDep = Annotated[ImageStorage, Depends(get_image_storage)]
