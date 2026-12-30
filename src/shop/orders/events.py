"""What can happen to an order, in the past tense, because it cannot be undone."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class OrderPlaced:
    order_id: UUID
    # Saved with the event, so that it can be recognized when it is loaded again.
    kind: Literal["order_placed"] = "order_placed"


# All events that exist. A second one will turn this into `OrderPlaced | ...`.
type Event = OrderPlaced
