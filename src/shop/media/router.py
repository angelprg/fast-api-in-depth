from uuid import UUID

from fastapi import APIRouter, status

from shop.database import SessionDep
from shop.media import service
from shop.media.ports import ImageStorageDep
from shop.media.schemas import ImageRead, UploadCreate, UploadPermission
from shop.users.dependencies import StaffOnly

router = APIRouter(prefix="/products/{product_id}/images", tags=["images"])


@router.post("/uploads", status_code=status.HTTP_201_CREATED, dependencies=[StaffOnly])
async def permit_upload(
    product_id: UUID, data: UploadCreate, session: SessionDep, storage: ImageStorageDep
) -> UploadPermission:
    """Step 1. The file itself goes to the storage, not to this API."""
    image_id, form = await service.permit_upload(
        session, storage, product_id, data.format
    )
    return UploadPermission(image_id=image_id, url=form.url, fields=form.fields)


# PUT, because the client knows the address and may repeat the request.
@router.put("/{image_id}", dependencies=[StaffOnly])
async def add_image(
    product_id: UUID, image_id: UUID, session: SessionDep, storage: ImageStorageDep
) -> ImageRead:
    """Step 2, after the upload. From now on, everybody can see the image."""
    image = await service.add_image(session, storage, product_id, image_id)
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
