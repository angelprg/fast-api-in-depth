from uuid import UUID

from fastapi import APIRouter, UploadFile, status

from shop.database import SessionDep
from shop.media import service
from shop.media.ports import ImageStorageDep
from shop.media.schemas import ImageRead
from shop.users.dependencies import StaffOnly

router = APIRouter(prefix="/products/{product_id}/images", tags=["images"])


# `UploadFile` makes FastAPI expect a form instead of JSON. It keeps small files in
# memory and writes larger ones to a temporary file.
@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[StaffOnly])
async def add_image(
    product_id: UUID, file: UploadFile, session: SessionDep, storage: ImageStorageDep
) -> ImageRead:
    # One byte more than allowed is enough to know that it is too large.
    data = await file.read(service.MAX_BYTES + 1)
    image = await service.add_image(session, storage, product_id, data)
    return ImageRead(id=image.id, url=storage.url(image.key))


@router.get("")
async def list_images(
    product_id: UUID, session: SessionDep, storage: ImageStorageDep
) -> list[ImageRead]:
    images = await service.list_images(session, product_id)
    return [ImageRead(id=image.id, url=storage.url(image.key)) for image in images]


@router.delete(
    "/{image_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[StaffOnly]
)
async def delete_image(
    product_id: UUID, image_id: UUID, session: SessionDep, storage: ImageStorageDep
) -> None:
    await service.delete_image(session, storage, product_id, image_id)
