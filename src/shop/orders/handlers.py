"""What the shop does after something has happened."""

from shop.database import SessionFactory
from shop.orders.events import OrderPlaced
from shop.orders.ports import MessageLine, OrderMessage, OrderMessenger
from shop.orders.repository import OrderRepository
from shop.users.public import email_of


async def announce_order(
    event: OrderPlaced, sessions: SessionFactory, messenger: OrderMessenger
) -> None:
    """Tell the store and the customer. Runs in a worker process."""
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
    await messenger.order_placed(message)
