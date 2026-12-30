import asyncio
import random
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, ClassVar

from fastapi import Depends, Request
from pydantic import PostgresDsn
from sqlalchemy import DateTime, Dialect, Integer, MetaData, TypeDecorator
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, MappedAsDataclass

from shop.config import Settings
from shop.errors import BusyError, ShopError
from shop.values import Money, Quantity


def create_engine(
    settings: Settings, process: str, url: PostgresDsn | None = None
) -> AsyncEngine:
    """Each process has one engine per server, with a connection pool of its own."""
    return create_async_engine(
        str(url or settings.database_url),
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout.total_seconds(),
        # PostgreSQL shows this name in the list of its connections.
        connect_args={"server_settings": {"application_name": f"shop {process}"}},
    )


def create_sessions(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # By default, objects forget their values on commit and load them again when used.
    # That hidden query does not work in async code, so it is turned off.
    return async_sessionmaker(engine, expire_on_commit=False)


class MoneyColumn(TypeDecorator[Money]):
    """An integer in the database, and `Money` in Python."""

    impl = Integer
    # The conversion never changes, so SQLAlchemy may reuse queries that contain it.
    cache_ok = True

    def process_bind_param(self, value: Money | None, dialect: Dialect) -> int | None:
        return None if value is None else value.minor

    def process_result_value(self, value: int | None, dialect: Dialect) -> Money | None:
        return None if value is None else Money(value)


class QuantityColumn(TypeDecorator[Quantity]):
    """An integer in the database, and `Quantity` in Python."""

    impl = Integer
    cache_ok = True

    def process_bind_param(
        self, value: Quantity | None, dialect: Dialect
    ) -> int | None:
        return None if value is None else value.pieces

    def process_result_value(
        self, value: int | None, dialect: Dialect
    ) -> Quantity | None:
        return None if value is None else Quantity(value)


class Base(MappedAsDataclass, DeclarativeBase, kw_only=True, eq=False):
    """The parent of all models. SQLAlchemy collects their tables in `metadata`.

    `kw_only` makes constructor arguments readable. `eq=False` keeps two different
    objects from being equal only because their fields have the same values.
    """

    # Without fixed names, a later migration could not refer to a constraint.
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
        }
    )
    type_annotation_map: ClassVar = {
        # Every datetime column stores a moment in time, not a local clock reading.
        datetime: DateTime(timezone=True),
        Money: MoneyColumn(),
        Quantity: QuantityColumn(),
    }


@contextmanager
def constraint_errors(errors: dict[str, ShopError]) -> Iterator[None]:
    """Turn the violation of a named constraint into one of our own errors."""
    try:
        yield
    except IntegrityError as error:
        for constraint, shop_error in errors.items():
            if f'"{constraint}"' in str(error.orig):
                raise shop_error from error
        raise


type SessionFactory = Callable[[], AsyncSession]


def get_sessions(request: Request) -> SessionFactory:
    """For code that needs a session of its own, because it outlives the request."""
    sessions: SessionFactory = request.app.state.sessions
    return sessions


SessionsDep = Annotated[SessionFactory, Depends(get_sessions)]


async def get_session(sessions: SessionsDep) -> AsyncIterator[AsyncSession]:
    """Give each request a session of its own, and close it afterwards.

    Closing discards everything that was not committed. Endpoints that change data
    commit explicitly, so that a failed commit can still become an error response.
    """
    async with sessions() as session:
        yield session


def get_reading_sessions(request: Request, sessions: SessionsDep) -> SessionFactory:
    """The replica, if there is one, and if nobody can notice that it is behind.

    Whoever sends a token may have changed something just now, and expects to see it.
    """
    replica: SessionFactory | None = request.app.state.replica_sessions
    if replica is None or "Authorization" in request.headers:
        return sessions
    return replica


async def get_reading_session(
    sessions: Annotated[SessionFactory, Depends(get_reading_sessions)],
) -> AsyncIterator[AsyncSession]:
    async with sessions() as session:
        yield session


# `scope="function"` closes the session when the endpoint returns. By default that
# happens after the response is sent, so a slow client would keep a connection busy.
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]

# For endpoints that only read, and whose answer may be a moment old.
ReadingSessionDep = Annotated[
    AsyncSession, Depends(get_reading_session, scope="function")
]

# For endpoints with `yield`. They return before they have produced anything, and
# `SessionDep` would be closed by then. Using a closed session silently opens it again,
# and nobody would return its connection.
StreamingSessionDep = Annotated[AsyncSession, Depends(get_session, scope="request")]


def get_serializable_sessions(request: Request) -> SessionFactory:
    sessions: SessionFactory = request.app.state.serializable_sessions
    return sessions


SerializableSessionsDep = Annotated[SessionFactory, Depends(get_serializable_sessions)]

# How PostgreSQL says "try that again": serialization failure, and deadlock.
RETRYABLE = {"40001", "40P01"}
MAX_ATTEMPTS = 10


async def run_serializable[T](
    sessions: SessionFactory, work: Callable[[AsyncSession], Awaitable[T]]
) -> T:
    """Do the work as if no other transaction existed, and commit it.

    PostgreSQL aborts transactions for which it cannot guarantee that. `work` then runs
    again from the beginning, so it must do nothing that a rollback cannot undo.
    """
    for attempt in range(MAX_ATTEMPTS):
        async with sessions() as session:
            try:
                result = await work(session)
                # Here, too, PostgreSQL can still refuse.
                await session.commit()
            except DBAPIError as error:
                if getattr(error.orig, "sqlstate", None) not in RETRYABLE:
                    raise
            else:
                return result
        # The random part keeps those who collided from meeting again. The session is
        # closed by now, so nobody waits with a connection in their hands.
        await asyncio.sleep(random.uniform(0, 0.01 * 2**attempt))
    raise BusyError("Too many people are doing this right now. Please try again.")
