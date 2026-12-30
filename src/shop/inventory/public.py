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


async def lock_items(
    session: AsyncSession, variant_ids: Collection[UUID]
) -> dict[UUID, StockItem]:
    """Load items that will be changed. Other transactions that want to change them
    wait here until this one ends, and then read the new values.

    The order matters. If two orders locked the same two rows in opposite directions,
    each would wait for the other forever.
    """
    query = (
        select(StockItem)
        .where(StockItem.variant_id.in_(variant_ids))
        .order_by(StockItem.variant_id)
        .with_for_update()
        # Overwrite what the session may have read earlier, without the lock.
        .execution_options(populate_existing=True)
    )
    return {item.variant_id: item for item in await session.scalars(query)}


async def available_stock(
    session: AsyncSession, variant_ids: Collection[UUID]
) -> dict[UUID, int]:
    """Return how many pieces can be ordered. A variant without stock has 0."""
    query = select(StockItem).where(StockItem.variant_id.in_(variant_ids))
    items = {item.variant_id: item for item in await session.scalars(query)}
    return {
        variant_id: items[variant_id].available if variant_id in items else 0
        for variant_id in variant_ids
    }


async def reserve_stock(session: AsyncSession, quantities: Mapping[UUID, int]) -> None:
    """Set pieces aside for an order, or raise an error if there are not enough."""
    items = await lock_items(session, quantities)
    for variant_id, quantity in quantities.items():
        item = items.get(variant_id)
        if item is None or item.available < quantity:
            raise NotEnoughStockError(variant_id, item.available if item else 0)
        item.reserved += quantity
    await session.flush()


async def release_stock(session: AsyncSession, quantities: Mapping[UUID, int]) -> None:
    """Make reserved pieces available again."""
    # A variant that was deleted since then has no stock, and nothing to release.
    for variant_id, item in (await lock_items(session, quantities)).items():
        item.reserved -= quantities[variant_id]
    await session.flush()


async def take_stock(session: AsyncSession, quantities: Mapping[UUID, int]) -> None:
    """Remove reserved pieces from the warehouse, because they were sold."""
    for variant_id, item in (await lock_items(session, quantities)).items():
        item.reserved -= quantities[variant_id]
        item.on_hand -= quantities[variant_id]
    await session.flush()
