from collections.abc import Sequence
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from shop.cart.public import cart_contents, empty_cart
from shop.catalog.public import find_variants
from shop.inventory.public import release_stock, reserve_stock, take_stock
from shop.orders.errors import (
    EmptyCartError,
    InvalidTransitionError,
    OrderNotFoundError,
    TooManyOpenOrdersError,
)
from shop.orders.models import Order, OrderLine, OrderStatus
from shop.orders.ports import MessageLine, OrderMessage
from shop.values import Money, Quantity

# From each status, the ones that may follow. An empty set is the end of the road.
TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING: frozenset({OrderStatus.CONFIRMED, OrderStatus.CANCELLED}),
    OrderStatus.CONFIRMED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}


async def check_open_orders(session: AsyncSession, user_id: UUID, limit: int) -> None:
    """Only reliable in a serializable transaction, since others may add orders."""
    query = (
        select(func.count())
        .select_from(Order)
        .where(Order.user_id == user_id, Order.status == OrderStatus.PENDING)
    )
    if (await session.scalar(query) or 0) >= limit:
        raise TooManyOpenOrdersError(limit)


class PlacedOrder(NamedTuple):
    order: Order
    # False if the same request had already been answered with this order.
    is_new: bool


async def place_order(
    session: AsyncSession,
    user_id: UUID,
    max_open_orders: int,
    idempotency_key: str | None = None,
) -> PlacedOrder:
    """Turn the cart into an order. All of it succeeds, or nothing happens.

    Every step uses the same session, and so the same transaction. If one of them
    fails, nobody commits, and PostgreSQL discards the others.
    """
    if idempotency_key is not None:
        earlier = await find_by_key(session, user_id, idempotency_key)
        if earlier is not None:
            return PlacedOrder(earlier, is_new=False)
    await check_open_orders(session, user_id, max_open_orders)
    quantities = await cart_contents(session, user_id)
    if not quantities:
        raise EmptyCartError
    # First, because from here on nobody can delete the variants: the changed stock
    # rows are locked until the commit.
    await reserve_stock(session, quantities)
    variants = await find_variants(session, quantities)
    order = Order(
        user_id=user_id,
        idempotency_key=idempotency_key,
        lines=[
            OrderLine(
                variant_id=variant_id,
                sku=variants[variant_id].sku,
                name=variants[variant_id].name,
                unit_price=Money(variants[variant_id].price_minor),
                quantity=Quantity(quantity),
            )
            for variant_id, quantity in quantities.items()
        ],
    )
    session.add(order)
    await empty_cart(session, user_id)
    await session.flush()
    # `created_at` was filled in by the database.
    await session.refresh(order, ["created_at"])
    return PlacedOrder(order, is_new=True)


async def find_by_key(session: AsyncSession, user_id: UUID, key: str) -> Order | None:
    query = (
        select(Order)
        .where(Order.user_id == user_id, Order.idempotency_key == key)
        .options(selectinload(Order.lines))
    )
    order: Order | None = await session.scalar(query)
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


async def get_order(
    session: AsyncSession, order_id: UUID, *, lock: bool = False
) -> Order:
    order = await session.get(
        Order, order_id, options=[selectinload(Order.lines)], with_for_update=lock
    )
    if order is None:
        raise OrderNotFoundError(order_id)
    return order


async def get_own_order(session: AsyncSession, order_id: UUID, user_id: UUID) -> Order:
    order = await get_order(session, order_id)
    # The same answer for "does not exist" and "is not yours". A different one would
    # confirm that the order exists.
    if order.user_id != user_id:
        raise OrderNotFoundError(order_id)
    return order


def order_message(order: Order, customer_email: str) -> OrderMessage:
    return OrderMessage(
        order_id=order.id,
        customer_email=customer_email,
        lines=[
            MessageLine(line.sku, line.name, line.quantity, line.total)
            for line in order.lines
        ],
        total=order.total,
    )


def change_status(order: Order, wanted: OrderStatus) -> None:
    if wanted not in TRANSITIONS[order.status]:
        raise InvalidTransitionError(order.status, wanted)
    order.status = wanted


def ordered_quantities(order: Order) -> dict[UUID, int]:
    return {line.variant_id: line.quantity.pieces for line in order.lines}


async def confirm_order(session: AsyncSession, order_id: UUID) -> Order:
    """The store accepts the order, and its pieces leave the warehouse."""
    order = await get_order(session, order_id, lock=True)
    change_status(order, OrderStatus.CONFIRMED)
    await take_stock(session, ordered_quantities(order))
    return order


async def cancel_order(session: AsyncSession, order_id: UUID) -> Order:
    """The store rejects the order, and others can buy its pieces."""
    order = await get_order(session, order_id, lock=True)
    change_status(order, OrderStatus.CANCELLED)
    await release_stock(session, ordered_quantities(order))
    return order
