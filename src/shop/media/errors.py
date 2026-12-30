from http import HTTPStatus
from uuid import UUID

from shop.errors import NotFoundError, ShopError


class ImageNotFoundError(NotFoundError):
    def __init__(self, image_id: UUID) -> None:
        super().__init__(f"There is no image {image_id}.")


class ImageTooLargeError(ShopError):
    status = HTTPStatus.CONTENT_TOO_LARGE

    def __init__(self, limit: int) -> None:
        super().__init__(f"An image may have at most {limit} bytes.")


class NotAnImageError(ShopError):
    status = HTTPStatus.UNSUPPORTED_MEDIA_TYPE

    def __init__(self) -> None:
        super().__init__("Only JPEG, PNG and WebP images are allowed.")


class StorageError(ShopError):
    status = HTTPStatus.SERVICE_UNAVAILABLE

    def __init__(self) -> None:
        super().__init__("Images cannot be saved at the moment.")
