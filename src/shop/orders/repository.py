from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from shop.orders.errors import OrderNotFoundError
from shop.orders.models import Order, OrderStatus


class OrderRepository:
    """Looks like a collection of orders, and hides that they are in a database.

    It returns whole orders, including their lines, because the rules of an order only
    work if nothing is missing.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        # Every order that this unit of work has dealt with.
        self.seen: set[Order] = set()

    async def add(self, order: Order) -> None:
        self.seen.add(order)
        self.session.add(order)
        await self.session.flush()
        # `created_at` was filled in by the database.
        await self.session.refresh(order, ["created_at"])

    async def get(self, order_id: UUID, *, lock: bool = False) -> Order:
        order = await self.session.get(
            Order, order_id, options=[selectinload(Order.lines)], with_for_update=lock
        )
        if order is None:
            raise OrderNotFoundError(order_id)
        self.seen.add(order)
        return order

    async def find_by_key(self, user_id: UUID, key: str) -> Order | None:
        query = (
            select(Order)
            .where(Order.user_id == user_id, Order.idempotency_key == key)
            .options(selectinload(Order.lines))
        )
        order: Order | None = await self.session.scalar(query)
        return order

    async def count_open(self, user_id: UUID) -> int:
        query = (
            select(func.count())
            .select_from(Order)
            .where(Order.user_id == user_id, Order.status == OrderStatus.PENDING)
        )
        return await self.session.scalar(query) or 0

    async def find_pending(
        self, created_before: datetime, limit: int = 100
    ) -> Sequence[UUID]:
        """The oldest orders that wait for a decision. Only their ids."""
        query = (
            select(Order.id)
            .where(
                Order.status == OrderStatus.PENDING, Order.created_at < created_before
            )
            .order_by(Order.created_at)
            .limit(limit)
        )
        return (await self.session.scalars(query)).all()
