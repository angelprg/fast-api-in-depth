from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from shop.database import constraint_errors
from shop.inventory.errors import UnknownVariantError
from shop.inventory.models import StockItem


async def set_on_hand(
    session: AsyncSession, variant_id: UUID, on_hand: int
) -> StockItem:
    """Record how many pieces were counted in the warehouse."""
    # Locked, because an order may be reserving pieces at this moment.
    item = await session.get(StockItem, variant_id, with_for_update=True)
    if item is None:
        item = StockItem(variant_id=variant_id, on_hand=on_hand)
        session.add(item)
    else:
        item.correct_count(on_hand)
    unknown = UnknownVariantError(variant_id)
    with constraint_errors({"fk_stock_items_variant_id": unknown}):
        await session.flush()
    return item
