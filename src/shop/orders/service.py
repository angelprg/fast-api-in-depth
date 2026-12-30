from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from shop.cart.public import cart_contents, empty_cart
from shop.catalog.public import find_variants
from shop.inventory.public import reserve_stock
from shop.orders.errors import EmptyCartError, OrderNotFoundError
from shop.orders.models import Order, OrderLine


async def place_order(session: AsyncSession, user_id: UUID) -> Order:
    """Turn the cart into an order. All of it succeeds, or nothing happens.

    Every step uses the same session, and so the same transaction. If one of them
    fails, nobody commits, and PostgreSQL discards the others.
    """
    quantities = await cart_contents(session, user_id)
    if not quantities:
        raise EmptyCartError
    # First, because from here on nobody can delete the variants: the changed stock
    # rows are locked until the commit.
    await reserve_stock(session, quantities)
    variants = await find_variants(session, quantities)
    order = Order(
        user_id=user_id,
        lines=[
            OrderLine(
                variant_id=variant_id,
                sku=variants[variant_id].sku,
                name=variants[variant_id].name,
                unit_price_minor=variants[variant_id].price_minor,
                quantity=quantity,
            )
            for variant_id, quantity in quantities.items()
        ],
    )
    session.add(order)
    await empty_cart(session, user_id)
    await session.flush()
    # `created_at` was filled in by the database.
    await session.refresh(order, ["created_at"])
    return order


async def list_orders(session: AsyncSession, user_id: UUID) -> Sequence[Order]:
    """Return the latest orders of a customer."""
    query = (
        select(Order)
        .where(Order.user_id == user_id)
        .order_by(Order.id.desc())
        .limit(50)
        .options(selectinload(Order.lines))
    )
    return (await session.scalars(query)).all()


async def get_order(session: AsyncSession, order_id: UUID, user_id: UUID) -> Order:
    order = await session.get(Order, order_id, options=[selectinload(Order.lines)])
    # The same answer for "does not exist" and "is not yours". A different one would
    # confirm that the order exists.
    if order is None or order.user_id != user_id:
        raise OrderNotFoundError(order_id)
    return order
