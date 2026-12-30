from uuid import UUID

from shop.errors import ConflictError, NotFoundError


class UnknownVariantError(NotFoundError):
    def __init__(self, variant_id: UUID) -> None:
        super().__init__(f"There is no variant with id {variant_id}.")


class StockReservedError(ConflictError):
    def __init__(self, reserved: int) -> None:
        super().__init__(f"{reserved} pieces are reserved for orders.")
