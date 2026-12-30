from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Header, status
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
from shop.orders.events import Event
from shop.orders.handlers import announce_order
from shop.orders.models import Order
from shop.orders.ports import OrderMessengerDep
from shop.orders.schemas import OrderRead
from shop.orders.unit_of_work import UnitOfWork
from shop.users.dependencies import CurrentUser, StaffOnly

router = APIRouter(prefix="/orders", tags=["orders"])


# There is no body: the order consists of what is in the cart.
@router.post("", status_code=status.HTTP_201_CREATED)
async def place_order(
    user: CurrentUser,
    session: SessionDep,
    serializable_sessions: SerializableSessionsDep,
    sessions: SessionsDep,
    messenger: OrderMessengerDep,
    settings: SettingsDep,
    background: BackgroundTasks,
    idempotency_key: Annotated[str | None, Header(min_length=1, max_length=255)] = None,
) -> OrderRead:
    """Send the same `Idempotency-Key` again to repeat a request safely."""
    # Returns the connection that was used to look up the user. Otherwise, each order
    # would need two at the same time.
    await session.commit()

    async def place(session: AsyncSession) -> tuple[Order, list[Event]]:
        uow = UnitOfWork(session)
        order = await service.place_order(
            uow, user.id, settings.max_open_orders, idempotency_key
        )
        return order, await uow.commit()

    # A repeated request has no events, since nothing has happened.
    order, events = await run_serializable(serializable_sessions, place)
    # Starts after the answer was sent. The session of this request is closed by then.
    for event in events:
        background.add_task(announce_order, event, sessions, messenger)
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
