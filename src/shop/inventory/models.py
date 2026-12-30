from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from shop.database import Base
from shop.inventory.errors import NotEnoughStockError, StockReservedError
from shop.values import Quantity


class StockItem(Base):
    """How many pieces of one variant there are.

    An aggregate with a single row. Only its methods change the two numbers.
    """

    __tablename__ = "stock_items"
    __table_args__ = (
        CheckConstraint(
            "reserved >= 0 AND reserved <= on_hand", name="reserved_within_on_hand"
        ),
    )

    # The table belongs to the catalog. A string is enough to refer to it, so this
    # module does not import the model.
    variant_id: Mapped[UUID] = mapped_column(
        ForeignKey("product_variants.id", ondelete="CASCADE"), primary_key=True
    )
    # Everything in the warehouse, including what is set aside for orders.
    on_hand: Mapped[int]
    reserved: Mapped[int] = mapped_column(default=0)

    @property
    def available(self) -> int:
        return self.on_hand - self.reserved

    def reserve(self, quantity: Quantity) -> None:
        """Set pieces aside for an order."""
        if quantity.pieces > self.available:
            raise NotEnoughStockError(self.variant_id, self.available)
        self.reserved += quantity.pieces

    def release(self, quantity: Quantity) -> None:
        """Make reserved pieces available again."""
        self.reserved -= quantity.pieces

    def take(self, quantity: Quantity) -> None:
        """Remove reserved pieces from the warehouse, because they were sold."""
        self.release(quantity)
        self.on_hand -= quantity.pieces

    def correct_count(self, on_hand: int) -> None:
        """Record how many pieces were counted in the warehouse."""
        if on_hand < self.reserved:
            raise StockReservedError(self.reserved)
        self.on_hand = on_hand
