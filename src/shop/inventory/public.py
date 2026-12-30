"""What other modules may use. Everything else in this package is private.

The functions return plain values, never models. A caller could otherwise change a
`StockItem` directly, without any of our rules.
"""

from collections.abc import Collection, Mapping
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from shop.inventory.errors import NotEnoughStockError
from shop.inventory.repository import StockRepository
from shop.values import Quantity


async def available_stock(
    session: AsyncSession, variant_ids: Collection[UUID]
) -> dict[UUID, int]:
    """Return how many pieces can be ordered. A variant without stock has 0."""
    items = await StockRepository(session).find(variant_ids)
    return {
        variant_id: items[variant_id].available if variant_id in items else 0
        for variant_id in variant_ids
    }


async def reserve_stock(session: AsyncSession, quantities: Mapping[UUID, int]) -> None:
    """Set pieces aside for an order, or raise an error if there are not enough."""
    items = await StockRepository(session).lock(quantities)
    for variant_id, quantity in quantities.items():
        item = items.get(variant_id)
        if item is None:
            raise NotEnoughStockError(variant_id, available=0)
        item.reserve(Quantity(quantity))
    await session.flush()


async def release_stock(session: AsyncSession, quantities: Mapping[UUID, int]) -> None:
    """Make reserved pieces available again."""
    # A variant that was deleted since then has no stock, and nothing to release.
    for variant_id, item in (await StockRepository(session).lock(quantities)).items():
        item.release(Quantity(quantities[variant_id]))
    await session.flush()


async def take_stock(session: AsyncSession, quantities: Mapping[UUID, int]) -> None:
    """Remove reserved pieces from the warehouse, because they were sold."""
    for variant_id, item in (await StockRepository(session).lock(quantities)).items():
        item.take(Quantity(quantities[variant_id]))
    await session.flush()
