from uuid import UUID

from pydantic import BaseModel


class ImageRead(BaseModel):
    id: UUID
    url: str
