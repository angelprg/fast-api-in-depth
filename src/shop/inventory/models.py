from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from shop.database import Base


class StockItem(Base):
    """How many pieces of one variant there are."""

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
