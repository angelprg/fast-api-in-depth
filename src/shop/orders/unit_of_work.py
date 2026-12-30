from sqlalchemy.ext.asyncio import AsyncSession

from shop.orders.outbox import save_events
from shop.orders.repository import OrderRepository


class UnitOfWork:
    """Everything that one request changes, saved together or not at all.

    The session already does this. In addition, this class saves what has happened.
    """

    def __init__(self, session: AsyncSession) -> None:
        # Passed on to other modules, so that their changes belong to it as well.
        self.session = session
        self.orders = OrderRepository(session)

    async def commit(self) -> None:
        """Save everything, and with it the events, in one transaction."""
        for order in self.orders.seen:
            save_events(self.session, order.events)
        await self.session.commit()
        for order in self.orders.seen:
            order.events.clear()
