from uuid import UUID

from shop.errors import ConflictError, NotFoundError


class ProductNotFoundError(NotFoundError):
    def __init__(self, product_id: UUID) -> None:
        super().__init__(f"There is no product with id {product_id}.")


class SlugTakenError(ConflictError):
    def __init__(self, slug: str) -> None:
        super().__init__(f"Another product already uses the slug '{slug}'.")
