from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from shop.database import SessionDep
from shop.inventory import public, service
from shop.inventory.schemas import (
    Availability,
    AvailabilityQuery,
    StockRead,
    StockUpdate,
)
from shop.users.dependencies import StaffOnly

router = APIRouter(prefix="/stock", tags=["inventory"])


@router.get("")
async def read_availability(
    query: Annotated[AvailabilityQuery, Query()], session: SessionDep
) -> list[Availability]:
    stock = await public.available_stock(session, query.variant_id)
    return [Availability(variant_id=id_, available=n) for id_, n in stock.items()]


# PUT, because sending the same count twice leaves the same result as sending it once.
@router.put("/{variant_id}", dependencies=[StaffOnly])
async def set_stock(
    variant_id: UUID, data: StockUpdate, session: SessionDep
) -> StockRead:
    item = await service.set_on_hand(session, variant_id, data.on_hand)
    await session.commit()
    return StockRead.model_validate(item)
