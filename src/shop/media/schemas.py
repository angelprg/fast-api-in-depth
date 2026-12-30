from uuid import UUID

from pydantic import BaseModel

from shop.media.formats import ImageFormat


class ImageRead(BaseModel):
    id: UUID
    url: str


class UploadCreate(BaseModel):
    format: ImageFormat


class UploadPermission(BaseModel):
    """Send a form with these fields and the file, called `file`, to the address."""

    image_id: UUID
    url: str
    fields: dict[str, str]
