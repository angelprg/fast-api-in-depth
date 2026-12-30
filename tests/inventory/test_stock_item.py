from uuid import uuid7

import pytest

from shop.inventory.errors import NotEnoughStockError, StockReservedError
from shop.inventory.models import StockItem
from shop.values import Quantity


@pytest.fixture
def item() -> StockItem:
    return StockItem(variant_id=uuid7(), on_hand=5, reserved=2)


def test_reserved_pieces_are_no_longer_available(item: StockItem) -> None:
    item.reserve(Quantity(3))

    assert (item.on_hand, item.reserved, item.available) == (5, 5, 0)


def test_nobody_can_reserve_more_than_there_is(item: StockItem) -> None:
    with pytest.raises(NotEnoughStockError, match="Only 3 pieces"):
        item.reserve(Quantity(4))

    assert item.available == 3


def test_released_pieces_stay_in_the_warehouse(item: StockItem) -> None:
    item.release(Quantity(2))

    assert (item.on_hand, item.reserved) == (5, 0)


def test_sold_pieces_leave_the_warehouse(item: StockItem) -> None:
    item.take(Quantity(2))

    assert (item.on_hand, item.reserved, item.available) == (3, 0, 3)


def test_the_count_cannot_be_lower_than_what_is_reserved(item: StockItem) -> None:
    with pytest.raises(StockReservedError):
        item.correct_count(1)
