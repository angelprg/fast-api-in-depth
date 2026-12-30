from collections.abc import Collection
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from shop.inventory.models import StockItem


def items_of(variant_ids: Collection[UUID]) -> Select[StockItem]:
    return select(StockItem).where(StockItem.variant_id.in_(variant_ids))


class StockRepository:
    """Looks like a collection of stock items, found by their variants."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add(self, item: StockItem) -> None:
        self.session.add(item)

    async def find(self, variant_ids: Collection[UUID]) -> dict[UUID, StockItem]:
        """Load items to look at them."""
        items = await self.session.scalars(items_of(variant_ids))
        return {item.variant_id: item for item in items}

    async def lock(self, variant_ids: Collection[UUID]) -> dict[UUID, StockItem]:
        """Load items to change them. Other transactions that want to do the same wait
        here until this one ends, and then read the new values.

        The order matters. If two orders locked the same two rows in opposite
        directions, each would wait for the other forever.
        """
        query = (
            items_of(variant_ids)
            .order_by(StockItem.variant_id)
            .with_for_update()
            # Overwrite what the session may have read earlier, without the lock.
            .execution_options(populate_existing=True)
        )
        items = await self.session.scalars(query)
        return {item.variant_id: item for item in items}
