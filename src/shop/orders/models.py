from collections.abc import Mapping
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid7

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from shop.database import Base
from shop.orders.errors import EmptyCartError, InvalidTransitionError
from shop.orders.events import Event, OrderCancelled, OrderConfirmed, OrderPlaced
from shop.values import Money, Quantity


class OrderStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"

    @property
    def can_change(self) -> bool:
        return bool(TRANSITIONS[self])


# From each status, the ones that may follow. An empty set is the end of the road.
TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING: frozenset({OrderStatus.CONFIRMED, OrderStatus.CANCELLED}),
    OrderStatus.CONFIRMED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}


class Order(Base):
    """An aggregate: the order and its lines are loaded, changed and saved together.

    Code outside this class calls its methods, and does not touch the lines or the
    status itself. The rules of an order are all in here.
    """

    __tablename__ = "orders"
    __table_args__ = (
        Index(None, "user_id", "id"),
        # The key only has to be unique for each customer. Rows without one never
        # conflict, because NULL is not equal to NULL.
        UniqueConstraint("user_id", "idempotency_key"),
        # Contains only orders that wait for a decision, so it stays small while the
        # table grows.
        Index(
            "ix_orders_pending",
            "created_at",
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, init=False, default_factory=uuid7
    )
    # RESTRICT: whoever has ordered something cannot simply be deleted.
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    # Chosen by the client, to recognize a request that is sent again.
    idempotency_key: Mapped[str | None] = mapped_column(default=None)
    # Text with a CHECK constraint, like the role of a user.
    status: Mapped[OrderStatus] = mapped_column(
        Enum(
            OrderStatus,
            name="status",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda statuses: [status.value for status in statuses],
        ),
        init=False,
        default=OrderStatus.PENDING,
        server_default=OrderStatus.PENDING.value,
    )
    created_at: Mapped[datetime] = mapped_column(init=False, server_default=func.now())
    lines: Mapped[list[OrderLine]] = relationship(
        default_factory=list, order_by="OrderLine.sku", lazy="raise"
    )

    @classmethod
    def place(
        cls,
        user_id: UUID,
        lines: list[OrderLine],
        idempotency_key: str | None = None,
    ) -> Order:
        if not lines:
            raise EmptyCartError
        order = cls(user_id=user_id, idempotency_key=idempotency_key, lines=lines)
        order.events.append(OrderPlaced(order.id))
        return order

    @property
    def events(self) -> list[Event]:
        """What has happened to this order since it was loaded. Not a column.

        Created on first use, because SQLAlchemy does not call `__init__` for objects
        that come from the database.
        """
        events: list[Event] = self.__dict__.setdefault("_events", [])
        return events

    def confirm(self) -> None:
        """The store accepts the order."""
        self._become(OrderStatus.CONFIRMED)
        self.events.append(OrderConfirmed(self.id))

    def cancel(self) -> None:
        """The store rejects the order."""
        self._become(OrderStatus.CANCELLED)
        self.events.append(OrderCancelled(self.id))

    def _become(self, wanted: OrderStatus) -> None:
        if wanted not in TRANSITIONS[self.status]:
            raise InvalidTransitionError(self.status, wanted)
        self.status = wanted

    @property
    def quantities(self) -> Mapping[UUID, int]:
        return {line.variant_id: line.quantity.pieces for line in self.lines}

    @property
    def total(self) -> Money:
        return sum((line.total for line in self.lines), start=Money(0))


class OutboxEntry(Base):
    """An event that has not reached the queue yet."""

    __tablename__ = "outbox"

    # Version 7 of UUIDs sorts by time, and so do the events.
    id: Mapped[UUID] = mapped_column(
        primary_key=True, init=False, default_factory=uuid7
    )
    event: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Where it comes from, such as the id of the request. Only for the log.
    context: Mapped[dict[str, str]] = mapped_column(JSONB, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(init=False, server_default=func.now())


class OrderLine(Base):
    """A copy of what was agreed. Later changes in the catalog do not reach it."""

    __tablename__ = "order_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price_minor >= 0", name="price_not_negative"),
    )

    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), init=False, primary_key=True
    )
    # Deliberately not a foreign key. The order stays when the variant is deleted.
    variant_id: Mapped[UUID] = mapped_column(primary_key=True)
    sku: Mapped[str]
    name: Mapped[str]
    # The column keeps its old name, so no migration is needed.
    unit_price: Mapped[Money] = mapped_column("unit_price_minor")
    quantity: Mapped[Quantity]

    @property
    def total(self) -> Money:
        return self.unit_price * self.quantity
