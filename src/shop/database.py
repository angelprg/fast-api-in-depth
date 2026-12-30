from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Give each request a session of its own, and close it afterwards.

    Closing discards everything that was not committed. Endpoints that change data
    commit explicitly, so that a failed commit can still become an error response.
    """
    sessions: async_sessionmaker[AsyncSession] = request.app.state.sessions
    async with sessions() as session:
        yield session


# `scope="function"` closes the session when the endpoint returns. By default that
# happens after the response is sent, so a slow client would keep a connection busy.
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]
