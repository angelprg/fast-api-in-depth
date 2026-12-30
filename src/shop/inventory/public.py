"""What other modules may use. Everything else in this package is private.

The functions return plain values, never models. A caller could otherwise change a
`StockItem` directly, without any of our rules.
"""

from collections.abc import Collection
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shop.inventory.models import StockItem


async def available_stock(
    session: AsyncSession, variant_ids: Collection[UUID]
) -> dict[UUID, int]:
    """Return how many pieces can be ordered. A variant without stock has 0."""
    query = select(StockItem).where(StockItem.variant_id.in_(variant_ids))
    found = {item.variant_id: item.available for item in await session.scalars(query)}
    return {variant_id: found.get(variant_id, 0) for variant_id in variant_ids}
