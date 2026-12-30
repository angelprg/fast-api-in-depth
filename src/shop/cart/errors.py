from uuid import UUID

from shop.cart.models import MAX_QUANTITY
from shop.errors import NotFoundError, ShopError


class UnknownVariantError(NotFoundError):
    def __init__(self, variant_id: UUID) -> None:
        super().__init__(f"There is no variant with id {variant_id}.")


class TooManyPiecesError(ShopError):
    def __init__(self) -> None:
        super().__init__(f"A cart holds at most {MAX_QUANTITY} pieces of a variant.")
