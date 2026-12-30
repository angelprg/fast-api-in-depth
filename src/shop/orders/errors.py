from http import HTTPStatus
from uuid import UUID

from shop.errors import ConflictError, NotFoundError, ShopError
from shop.orders.models import OrderStatus


class EmptyCartError(ConflictError):
    def __init__(self) -> None:
        super().__init__("The cart is empty.")


class OrderNotFoundError(NotFoundError):
    def __init__(self, order_id: UUID) -> None:
        super().__init__(f"There is no order with id {order_id}.")


class InvalidTransitionError(ConflictError):
    def __init__(self, current: OrderStatus, wanted: OrderStatus) -> None:
        super().__init__(f"The order is {current}, so it cannot become {wanted}.")


class MessengerError(ShopError):
    """The store could not be told about an order."""

    status = HTTPStatus.SERVICE_UNAVAILABLE

    def __init__(self) -> None:
        super().__init__("The store cannot be reached. Please try again later.")


class TooManyOpenOrdersError(ConflictError):
    def __init__(self, limit: int) -> None:
        super().__init__(
            f"You already have {limit} orders that the store has not confirmed yet."
        )
