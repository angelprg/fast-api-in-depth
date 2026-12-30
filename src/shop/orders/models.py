from datetime import datetime
from uuid import UUID, uuid7

from sqlalchemy import CheckConstraint, ForeignKey, Index, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from shop.database import Base


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (Index(None, "user_id", "id"),)

    id: Mapped[UUID] = mapped_column(
        primary_key=True, init=False, default_factory=uuid7
    )
    # RESTRICT: whoever has ordered something cannot simply be deleted.
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(init=False, server_default=func.now())
    lines: Mapped[list[OrderLine]] = relationship(
        default_factory=list, order_by="OrderLine.sku", lazy="raise"
    )

    @property
    def total_minor(self) -> int:
        return sum(line.total_minor for line in self.lines)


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
    unit_price_minor: Mapped[int]
    quantity: Mapped[int]

    @property
    def total_minor(self) -> int:
        return self.unit_price_minor * self.quantity
