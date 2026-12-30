"""What other modules may use. Everything else in this package is private.

The functions return plain values, never models. A caller could otherwise change a
`StockItem` directly, without any of our rules.
"""

from collections.abc import Collection, Mapping
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shop.inventory.errors import NotEnoughStockError
from shop.inventory.models import StockItem


async def available_stock(
    session: AsyncSession, variant_ids: Collection[UUID]
) -> dict[UUID, int]:
    """Return how many pieces can be ordered. A variant without stock has 0."""
    query = select(StockItem).where(StockItem.variant_id.in_(variant_ids))
    found = {item.variant_id: item.available for item in await session.scalars(query)}
    return {variant_id: found.get(variant_id, 0) for variant_id in variant_ids}


async def reserve_stock(session: AsyncSession, quantities: Mapping[UUID, int]) -> None:
    """Set pieces aside for an order, or raise an error if there are not enough.

    Not safe yet when two orders arrive at the same time. See steps 48 and 49.
    """
    query = select(StockItem).where(StockItem.variant_id.in_(quantities))
    items = {item.variant_id: item for item in await session.scalars(query)}
    for variant_id, quantity in quantities.items():
        item = items.get(variant_id)
        if item is None or item.available < quantity:
            raise NotEnoughStockError(variant_id, item.available if item else 0)
        item.reserved += quantity
    await session.flush()
