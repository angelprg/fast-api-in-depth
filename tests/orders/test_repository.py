from uuid import uuid7

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from test_order import make_line

from shop.orders.errors import OrderNotFoundError
from shop.orders.events import OrderPlaced
from shop.orders.models import Order, OutboxEntry
from shop.orders.outbox import EVENTS
from shop.orders.unit_of_work import UnitOfWork
from shop.users.models import User
from shop.values import Money


@pytest.fixture
async def order(session: AsyncSession) -> Order:
    user = User(email="ana@example.com", password_hash="not a hash")
    session.add(user)
    await session.flush()
    return Order.place(user.id, [make_line(1999, 2), make_line(500)], "a key")


async def test_an_order_is_loaded_as_a_whole(
    session: AsyncSession, order: Order
) -> None:
    uow = UnitOfWork(session)
    await uow.orders.add(order)
    await uow.commit()
    # Forget everything, so that the order really comes from the database.
    session.expunge_all()

    loaded = await uow.orders.get(order.id)

    assert loaded is not order
    assert loaded.total == Money(4498)


async def test_only_open_orders_count(session: AsyncSession, order: Order) -> None:
    uow = UnitOfWork(session)
    await uow.orders.add(order)
    assert await uow.orders.count_open(order.user_id) == 1

    order.confirm()

    assert await uow.orders.count_open(order.user_id) == 0


async def test_a_key_belongs_to_a_customer(session: AsyncSession, order: Order) -> None:
    uow = UnitOfWork(session)
    await uow.orders.add(order)

    assert await uow.orders.find_by_key(order.user_id, "a key") is order
    assert await uow.orders.find_by_key(uuid7(), "a key") is None


async def test_an_unknown_order_is_an_error(session: AsyncSession) -> None:
    with pytest.raises(OrderNotFoundError):
        await UnitOfWork(session).orders.get(uuid7())


async def test_a_commit_saves_each_event_once(
    session: AsyncSession, order: Order
) -> None:
    uow = UnitOfWork(session)
    await uow.orders.add(order)

    await uow.commit()
    await uow.commit()

    [entry] = await session.scalars(select(OutboxEntry))
    assert EVENTS.validate_python(entry.event) == OrderPlaced(order.id)


async def test_an_order_from_the_database_has_no_old_events(
    session: AsyncSession, order: Order
) -> None:
    await UnitOfWork(session).orders.add(order)
    await session.commit()
    session.expunge_all()

    assert (await UnitOfWork(session).orders.get(order.id)).events == []
