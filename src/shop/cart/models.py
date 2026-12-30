from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from shop.database import Base

MAX_QUANTITY = 99


class CartItem(Base):
    """One line of a cart. The cart itself is simply all the lines of a customer."""

    __tablename__ = "cart_items"
    __table_args__ = (
        CheckConstraint(f"quantity BETWEEN 1 AND {MAX_QUANTITY}", name="quantity"),
    )

    # Two columns form the key, so a variant can only be in a cart once.
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # When a variant is removed from the catalog, it also leaves every cart.
    variant_id: Mapped[UUID] = mapped_column(
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    quantity: Mapped[int]
    added_at: Mapped[datetime] = mapped_column(init=False, server_default=func.now())
