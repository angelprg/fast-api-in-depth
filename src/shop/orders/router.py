import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, status
from sqlalchemy.ext.asyncio import AsyncSession

from shop.config import SettingsDep
from shop.database import SerializableSessionsDep, SessionDep, run_serializable
from shop.orders import service
from shop.orders.dependencies import UnitOfWorkDep
from shop.orders.errors import MessengerError
from shop.orders.ports import OrderMessengerDep
from shop.orders.schemas import OrderRead
from shop.orders.unit_of_work import UnitOfWork
from shop.users.dependencies import CurrentUser, StaffOnly

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/orders", tags=["orders"])


# There is no body: the order consists of what is in the cart.
@router.post("", status_code=status.HTTP_201_CREATED)
async def place_order(
    user: CurrentUser,
    session: SessionDep,
    sessions: SerializableSessionsDep,
    messenger: OrderMessengerDep,
    settings: SettingsDep,
    idempotency_key: Annotated[str | None, Header(min_length=1, max_length=255)] = None,
) -> OrderRead:
    """Send the same `Idempotency-Key` again to repeat a request safely."""
    # Returns the connection that was used to look up the user. Otherwise, each order
    # would need two at the same time.
    await session.commit()

    async def place(session: AsyncSession) -> service.PlacedOrder:
        uow = UnitOfWork(session)
        placed = await service.place_order(
            uow, user.id, settings.max_open_orders, idempotency_key
        )
        await uow.commit()
        return placed

    order, is_new = await run_serializable(sessions, place)
    if not is_new:
        return OrderRead.model_validate(order)
    try:
        await messenger.order_placed(service.order_message(order, user.email))
    except MessengerError:
        # The order is saved, so the customer must not see an error. The store does not
        # know about it yet. Step 66 closes this gap.
        logger.exception("Nobody was told about order %s", order.id)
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
