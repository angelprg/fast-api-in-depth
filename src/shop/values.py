"""Values that know their own rules. All modules may use them.

They have no identity: two amounts of 19.99 are the same, just like two threes. And they
never change. Calculating with them creates new ones.
"""

from dataclasses import dataclass


# `order` adds comparisons such as `<`.
@dataclass(frozen=True, slots=True, order=True)
class Quantity:
    """How many pieces somebody wants. At least one, or they would want nothing."""

    pieces: int

    def __post_init__(self) -> None:
        if self.pieces < 1:
            raise ValueError(f"A quantity must be at least 1, not {self.pieces}")

    def __str__(self) -> str:
        return str(self.pieces)


@dataclass(frozen=True, slots=True, order=True)
class Money:
    """An amount in euros, stored in cents, because floats cannot represent 0.10."""

    minor: int

    def __post_init__(self) -> None:
        if self.minor < 0:
            raise ValueError(f"An amount must not be negative: {self.minor}")

    def __add__(self, other: Money) -> Money:
        return Money(self.minor + other.minor)

    # There is no `Money * Money`, because square euros do not exist.
    def __mul__(self, quantity: Quantity) -> Money:
        return Money(self.minor * quantity.pieces)

    def __str__(self) -> str:
        return f"{self.minor // 100}.{self.minor % 100:02} EUR"
