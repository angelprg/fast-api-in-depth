"""What the shop does after something has happened."""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from shop.orders.errors import MessengerError
from shop.orders.events import OrderPlaced
from shop.orders.ports import MessageLine, OrderMessage, OrderMessenger
from shop.orders.repository import OrderRepository
from shop.users.public import email_of

logger = logging.getLogger(__name__)


async def announce_order(
    event: OrderPlaced, session: AsyncSession, messenger: OrderMessenger
) -> None:
    """Tell the store and the customer."""
    order = await OrderRepository(session).get(event.order_id)
    message = OrderMessage(
        order_id=order.id,
        customer_email=await email_of(session, order.user_id),
        lines=[
            MessageLine(line.sku, line.name, line.quantity, line.total)
            for line in order.lines
        ],
        total=order.total,
    )
    # Returns the connection to the pool before we wait for the mail server.
    await session.commit()
    try:
        await messenger.order_placed(message)
    except MessengerError:
        # The order is saved, so the customer must not see an error. The store does not
        # know about it yet. Step 66 closes this gap.
        logger.exception("Nobody was told about order %s", order.id)
