from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, ClassVar

from fastapi import Depends, Request
from sqlalchemy import DateTime, MetaData
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, MappedAsDataclass

from shop.errors import ShopError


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
    # Every datetime column stores a moment in time, not a local clock reading.
    type_annotation_map: ClassVar = {datetime: DateTime(timezone=True)}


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
