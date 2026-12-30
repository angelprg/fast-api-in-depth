"""The rules of an order. No database, no HTTP, and no `await`."""

from collections.abc import Callable
from uuid import uuid7

import pytest

from shop.orders.errors import EmptyCartError, InvalidTransitionError
from shop.orders.events import OrderCancelled, OrderConfirmed, OrderPlaced
from shop.orders.models import Order, OrderLine, OrderStatus
from shop.values import Money, Quantity


def make_line(price: int = 1999, pieces: int = 1) -> OrderLine:
    return OrderLine(
        variant_id=uuid7(),
        sku="SHIRT-M",
        name="Shirt, Size M",
        unit_price=Money(price),
        quantity=Quantity(pieces),
    )


def test_an_order_adds_up_its_lines() -> None:
    order = Order.place(uuid7(), [make_line(1999, 2), make_line(500)])

    assert order.status is OrderStatus.PENDING
    assert order.total == Money(4498)


def test_an_order_records_that_it_was_placed() -> None:
    order = Order.place(uuid7(), [make_line()])

    assert order.events == [OrderPlaced(order.id)]


@pytest.mark.parametrize(
    ("decide", "event"),
    [(Order.confirm, OrderConfirmed), (Order.cancel, OrderCancelled)],
)
def test_an_order_records_the_decision(
    decide: Callable[[Order], None], event: type[OrderConfirmed | OrderCancelled]
) -> None:
    order = Order.place(uuid7(), [make_line()])

    decide(order)

    assert order.events[-1] == event(order.id)


def test_an_order_needs_a_line() -> None:
    with pytest.raises(EmptyCartError):
        Order.place(uuid7(), [])


@pytest.mark.parametrize("decide", [Order.confirm, Order.cancel])
@pytest.mark.parametrize("change_mind", [Order.confirm, Order.cancel])
def test_a_decision_is_final(
    decide: Callable[[Order], None], change_mind: Callable[[Order], None]
) -> None:
    order = Order.place(uuid7(), [make_line()])
    decide(order)
    decided = order.status

    with pytest.raises(InvalidTransitionError):
        change_mind(order)

    assert order.status is decided
