from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from shop.config import Settings
from shop.database import SessionDep
from shop.main import create_app


def app_that_records_sessions(seen: list[AsyncSession]) -> FastAPI:
    app = create_app(Settings(_env_file=None))

    def record(session: SessionDep) -> None:
        seen.append(session)

    @app.get("/sessions")
    async def use_session(
        session: SessionDep, recorded: Annotated[None, Depends(record)]
    ) -> None:
        seen.append(session)

    return app


def test_everything_in_one_request_shares_a_session() -> None:
    seen: list[AsyncSession] = []

    # `with` runs the lifespan. No connection is opened, because nothing is queried.
    with TestClient(app_that_records_sessions(seen)) as client:
        client.get("/sessions")

    assert seen[0] is seen[1]


def test_every_request_gets_a_new_session() -> None:
    seen: list[AsyncSession] = []

    with TestClient(app_that_records_sessions(seen)) as client:
        client.get("/sessions")
        client.get("/sessions")

    assert seen[0] is not seen[2]
