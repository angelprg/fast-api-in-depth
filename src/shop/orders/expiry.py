"""Orders that the store does not answer must not keep their pieces forever."""

import logging
from datetime import UTC, datetime, timedelta

from shop.database import SessionFactory
from shop.orders.errors import InvalidTransitionError
from shop.orders.repository import OrderRepository
from shop.orders.service import cancel_order
from shop.orders.unit_of_work import UnitOfWork

logger = logging.getLogger(__name__)


async def cancel_expired_orders(sessions: SessionFactory, lifetime: timedelta) -> int:
    """Cancel orders that have been pending for too long, and return their number."""
    async with sessions() as session:
        order_ids = await OrderRepository(session).find_pending(
            created_before=datetime.now(UTC) - lifetime
        )
    count = 0
    # A transaction for each, so that a few locked rows never stop the whole shop, and
    # one failure does not undo the others.
    for order_id in order_ids:
        async with sessions() as session:
            uow = UnitOfWork(session)
            try:
                # Waits for a lock, then looks at the status once more.
                await cancel_order(uow, order_id)
            except InvalidTransitionError:
                logger.info("The store was faster than the expiry of %s", order_id)
                continue
            await uow.commit()
            count += 1
    return count
