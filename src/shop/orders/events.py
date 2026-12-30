"""What can happen to an order, in the past tense, because it cannot be undone."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class OrderPlaced:
    order_id: UUID


# All events that exist. A second one will turn this into `OrderPlaced | ...`.
type Event = OrderPlaced
