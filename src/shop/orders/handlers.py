"""What the shop does after something has happened."""

import logging

from shop.database import SessionFactory
from shop.orders.errors import MessengerError
from shop.orders.events import OrderPlaced
from shop.orders.ports import MessageLine, OrderMessage, OrderMessenger
from shop.orders.repository import OrderRepository
from shop.users.public import email_of

logger = logging.getLogger(__name__)


async def announce_order(
    event: OrderPlaced, sessions: SessionFactory, messenger: OrderMessenger
) -> None:
    """Tell the store and the customer. Runs when the request is already over."""
    # The connection is back in the pool before we wait for the mail server.
    async with sessions() as session:
        order = await OrderRepository(session).get(event.order_id)
        customer_email = await email_of(session, order.user_id)
    message = OrderMessage(
        order_id=order.id,
        customer_email=customer_email,
        lines=[
            MessageLine(line.sku, line.name, line.quantity, line.total)
            for line in order.lines
        ],
        total=order.total,
    )
    try:
        await messenger.order_placed(message)
    except MessengerError:
        # The order is saved, so the customer must not see an error. The store does not
        # know about it yet. Step 66 closes this gap.
        logger.exception("Nobody was told about order %s", order.id)
