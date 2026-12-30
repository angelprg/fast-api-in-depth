from uuid import UUID

from shop.errors import ConflictError, NotFoundError


class EmptyCartError(ConflictError):
    def __init__(self) -> None:
        super().__init__("The cart is empty.")


class OrderNotFoundError(NotFoundError):
    def __init__(self, order_id: UUID) -> None:
        super().__init__(f"There is no order with id {order_id}.")
