from sqlalchemy.ext.asyncio import AsyncSession

from shop.orders.events import Event
from shop.orders.repository import OrderRepository


class UnitOfWork:
    """Everything that one request changes, saved together or not at all.

    The session already does this. In addition, this class finds out what has happened.
    """

    def __init__(self, session: AsyncSession) -> None:
        # Passed on to other modules, so that their changes belong to it as well.
        self.session = session
        self.orders = OrderRepository(session)

    async def commit(self) -> list[Event]:
        """Save everything, and return the events. If saving fails, there are none."""
        events = [event for order in self.orders.seen for event in order.events]
        await self.session.commit()
        for order in self.orders.seen:
            order.events.clear()
        return events
