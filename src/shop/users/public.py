"""What other modules may use to find out about a user who is not calling."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shop.users.models import User


async def email_of(session: AsyncSession, user_id: UUID) -> str:
    return (await session.scalars(select(User.email).where(User.id == user_id))).one()
