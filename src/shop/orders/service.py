from collections.abc import Sequence
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from shop.cart.public import cart_contents, empty_cart
from shop.catalog.public import find_variants
from shop.inventory.public import release_stock, reserve_stock, take_stock
from shop.orders.errors import OrderNotFoundError, TooManyOpenOrdersError
from shop.orders.models import Order, OrderLine
from shop.orders.ports import MessageLine, OrderMessage
from shop.orders.unit_of_work import UnitOfWork
from shop.values import Money, Quantity


class PlacedOrder(NamedTuple):
    order: Order
    # False if the same request had already been answered with this order.
    is_new: bool


async def place_order(
    uow: UnitOfWork,
    user_id: UUID,
    max_open_orders: int,
    idempotency_key: str | None = None,
) -> PlacedOrder:
    """Turn the cart into an order. All of it succeeds, or nothing happens.

    Every step belongs to the same unit of work. If one of them fails, nobody commits,
    and PostgreSQL discards the others.

    The limit is only reliable in a serializable transaction, since the customer may be
    placing another order at this moment.
    """
    if idempotency_key is not None:
        earlier = await uow.orders.find_by_key(user_id, idempotency_key)
        if earlier is not None:
            return PlacedOrder(earlier, is_new=False)
    if await uow.orders.count_open(user_id) >= max_open_orders:
        raise TooManyOpenOrdersError(max_open_orders)
    quantities = await cart_contents(uow.session, user_id)
    # First, because from here on nobody can delete the variants: the changed stock
    # rows are locked until the commit.
    await reserve_stock(uow.session, quantities)
    variants = await find_variants(uow.session, quantities)
    order = Order.place(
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
    await uow.orders.add(order)
    await empty_cart(uow.session, user_id)
    return PlacedOrder(order, is_new=True)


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


async def get_own_order(uow: UnitOfWork, order_id: UUID, user_id: UUID) -> Order:
    order = await uow.orders.get(order_id)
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


async def confirm_order(uow: UnitOfWork, order_id: UUID) -> Order:
    """The store accepts the order, and its pieces leave the warehouse."""
    order = await uow.orders.get(order_id, lock=True)
    order.confirm()
    await take_stock(uow.session, order.quantities)
    return order


async def cancel_order(uow: UnitOfWork, order_id: UUID) -> Order:
    """The store rejects the order, and others can buy its pieces."""
    order = await uow.orders.get(order_id, lock=True)
    order.cancel()
    await release_stock(uow.session, order.quantities)
    return order
