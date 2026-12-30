from dataclasses import FrozenInstanceError

import pytest

from shop.values import Money, Quantity


def test_values_are_equal_if_their_content_is() -> None:
    assert Money(1999) == Money(1999)
    assert len({Money(1999), Money(1999), Money(2000)}) == 2


def test_money_can_be_added_and_multiplied() -> None:
    assert Money(1999) * Quantity(2) + Money(2) == Money(4000)


@pytest.mark.parametrize(
    ("money", "text"), [(Money(1999), "19.99 EUR"), (Money(5), "0.05 EUR")]
)
def test_money_can_be_read(money: Money, text: str) -> None:
    assert str(money) == text


@pytest.mark.parametrize("pieces", [0, -1])
def test_nobody_can_want_less_than_one_piece(pieces: int) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        Quantity(pieces)


def test_an_amount_cannot_be_negative() -> None:
    with pytest.raises(ValueError, match="negative"):
        Money(-1)


def test_values_never_change() -> None:
    with pytest.raises(FrozenInstanceError):
        Money(1999).minor = 1  # type: ignore[misc]
