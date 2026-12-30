"""What other modules may use. Everything else in this package is private."""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from shop.cart.models import CartItem


async def cart_contents(session: AsyncSession, user_id: UUID) -> dict[UUID, int]:
    """Return the quantity of each variant in the cart, oldest line first."""
    query = (
        select(CartItem.variant_id, CartItem.quantity)
        .where(CartItem.user_id == user_id)
        .order_by(CartItem.added_at, CartItem.variant_id)
    )
    return {
        variant_id: quantity for variant_id, quantity in await session.execute(query)
    }


async def empty_cart(session: AsyncSession, user_id: UUID) -> None:
    await session.execute(delete(CartItem).where(CartItem.user_id == user_id))
