from sqlalchemy.ext.asyncio import AsyncSession

from shop.orders.repository import OrderRepository


class UnitOfWork:
    """Everything that one request changes, saved together or not at all.

    The session already does this. The class adds a place where the repositories of a
    transaction are found, and a single way to end it.
    """

    def __init__(self, session: AsyncSession) -> None:
        # Passed on to other modules, so that their changes belong to it as well.
        self.session = session
        self.orders = OrderRepository(session)

    async def commit(self) -> None:
        await self.session.commit()
