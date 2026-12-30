"""Gives an account the staff role: `python -m shop.make_staff ana@example.com`.

There is no endpoint for this. Somebody has to be the first member of the staff, and
whoever can run commands on the server already has full access.
"""

import asyncio
import sys

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from shop.config import Settings
from shop.models import user_models


async def make_staff(session: AsyncSession, email: str) -> bool:
    """Return whether an account with this address exists."""
    user = user_models.User
    result = await session.execute(
        update(user)
        .where(user.email == email.lower())
        .values(role=user_models.Role.STAFF)
        .returning(user.id)
    )
    return result.first() is not None


async def main(email: str) -> None:
    engine = create_async_engine(str(Settings().database_url))
    async with AsyncSession(engine) as session:
        found = await make_staff(session, email)
        await session.commit()
    await engine.dispose()
    print("Done." if found else "There is no account with this address.")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
