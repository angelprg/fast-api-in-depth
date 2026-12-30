from http import HTTPStatus
from uuid import UUID

from shop.errors import ConflictError, NotFoundError, ShopError


class ImageNotFoundError(NotFoundError):
    def __init__(self, image_id: UUID) -> None:
        super().__init__(f"There is no image {image_id}.")


class NothingUploadedError(ConflictError):
    def __init__(self) -> None:
        super().__init__("The file has not arrived in the storage.")


class NotAnImageError(ShopError):
    status = HTTPStatus.UNSUPPORTED_MEDIA_TYPE

    def __init__(self) -> None:
        super().__init__("The file is not an image of the promised format.")


class StorageError(ShopError):
    status = HTTPStatus.SERVICE_UNAVAILABLE

    def __init__(self) -> None:
        super().__init__("Images cannot be saved at the moment.")
