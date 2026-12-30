"""What this module needs from the outside world, described in its own words.

A port is an interface that belongs to its user. The adapters that fulfil it, such as
the one that sends emails, live elsewhere and import this file, never the reverse.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Protocol
from uuid import UUID

from fastapi import Depends, Request

from shop.values import Money, Quantity


@dataclass(frozen=True, slots=True)
class MessageLine:
    sku: str
    name: str
    quantity: Quantity
    total: Money


@dataclass(frozen=True, slots=True)
class OrderMessage:
    order_id: UUID
    customer_email: str
    lines: Sequence[MessageLine]
    total: Money


# A class fulfils a Protocol by having these methods. It does not have to inherit from
# it, or even know about it. Type checkers compare the signatures.
class OrderMessenger(Protocol):
    async def order_placed(self, message: OrderMessage) -> None:
        """Tell the store and the customer, or raise MessengerError."""


def get_order_messenger(request: Request) -> OrderMessenger:
    messenger: OrderMessenger = request.app.state.order_messenger
    return messenger


OrderMessengerDep = Annotated[OrderMessenger, Depends(get_order_messenger)]
