from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid7

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Index, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from shop.database import Base
from shop.values import Money, Quantity


class OrderStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index(None, "user_id", "id"),
        # The key only has to be unique for each customer. Rows without one never
        # conflict, because NULL is not equal to NULL.
        UniqueConstraint("user_id", "idempotency_key"),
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

    @property
    def total(self) -> Money:
        return sum((line.total for line in self.lines), start=Money(0))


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
