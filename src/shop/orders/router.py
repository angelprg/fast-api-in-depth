from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, status
from fastapi.sse import EventSourceResponse
from sqlalchemy.ext.asyncio import AsyncSession

from shop.config import SettingsDep
from shop.database import (
    SerializableSessionsDep,
    SessionDep,
    SessionsDep,
    run_serializable,
)
from shop.orders import service
from shop.orders.dependencies import UnitOfWorkDep
from shop.orders.live import LiveUpdatesDep
from shop.orders.models import Order
from shop.orders.schemas import OrderRead, OrderStatusRead
from shop.orders.unit_of_work import UnitOfWork
from shop.users.dependencies import CurrentUser, StaffOnly

router = APIRouter(prefix="/orders", tags=["orders"])


# There is no body: the order consists of what is in the cart.
@router.post("", status_code=status.HTTP_201_CREATED)
async def place_order(
    user: CurrentUser,
    session: SessionDep,
    serializable_sessions: SerializableSessionsDep,
    settings: SettingsDep,
    idempotency_key: Annotated[str | None, Header(min_length=1, max_length=255)] = None,
) -> OrderRead:
    """Send the same `Idempotency-Key` again to repeat a request safely."""
    # Returns the connection that was used to look up the user. Otherwise, each order
    # would need two at the same time.
    await session.commit()

    async def place(session: AsyncSession) -> Order:
        uow = UnitOfWork(session)
        order = await service.place_order(
            uow, user.id, settings.max_open_orders, idempotency_key
        )
        await uow.commit()
        return order

    order = await run_serializable(serializable_sessions, place)
    return OrderRead.model_validate(order)


@router.get("")
async def list_orders(user: CurrentUser, session: SessionDep) -> list[OrderRead]:
    orders = await service.list_orders(session, user.id)
    return [OrderRead.model_validate(order) for order in orders]


@router.get("/{order_id}")
async def read_order(
    order_id: UUID, user: CurrentUser, uow: UnitOfWorkDep
) -> OrderRead:
    order = await service.get_own_order(uow, order_id, user.id)
    return OrderRead.model_validate(order)


async def watched_order(order_id: UUID, user: CurrentUser, uow: UnitOfWorkDep) -> UUID:
    """Must be a dependency. Inside a stream, it is too late to answer with 404."""
    order = await service.get_own_order(uow, order_id, user.id)
    return order.id


@router.get("/{order_id}/events", response_class=EventSourceResponse)
async def follow_order(
    order_id: Annotated[UUID, Depends(watched_order)],
    sessions: SessionsDep,
    updates: LiveUpdatesDep,
) -> AsyncIterator[OrderStatusRead]:
    """Send the status now, and each time it changes, until it is final.

    The stream also ends if this process has to stop. Browsers then connect again by
    themselves, and reach another process.
    """
    last = None
    # Listen first, and look then. The other way round, we would miss a change that
    # happens in between.
    with updates.watch(order_id) as until_changed:
        while (last is None or last.can_change) and not updates.is_stopping:
            # A session for each look. Between two of them, hours may pass.
            async with sessions() as session:
                status = await service.get_status(session, order_id)
            if status != last:
                yield OrderStatusRead(status=status)
            last = status
            if status.can_change:
                await until_changed()


# The verb is part of the path. `PATCH {"status": "confirmed"}` would look like editing
# a field, although it moves stock and cannot be undone.
@router.post("/{order_id}/confirm", dependencies=[StaffOnly])
async def confirm_order(order_id: UUID, uow: UnitOfWorkDep) -> OrderRead:
    order = await service.confirm_order(uow, order_id)
    await uow.commit()
    return OrderRead.model_validate(order)


@router.post("/{order_id}/cancel", dependencies=[StaffOnly])
async def cancel_order(order_id: UUID, uow: UnitOfWorkDep) -> OrderRead:
    order = await service.cancel_order(uow, order_id)
    await uow.commit()
    return OrderRead.model_validate(order)
