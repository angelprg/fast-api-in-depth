from datetime import UTC, datetime

import pytest
from httpx2 import AsyncClient, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from shop.users.models import RefreshToken


async def refresh(client: AsyncClient, token: str) -> Response:
    return await client.post("/auth/refresh", json={"refresh_token": token})


@pytest.fixture
async def first_token(client: AsyncClient) -> str:
    """The refresh token of a fresh login."""
    password = "correct horse battery"
    await client.post("/users", json={"email": "ana@example.com", "password": password})
    form = {"username": "ana@example.com", "password": password}
    token: str = (await client.post("/auth/token", data=form)).json()["refresh_token"]
    return token


async def test_a_refresh_returns_two_working_tokens(
    client: AsyncClient, first_token: str
) -> None:
    pair = (await refresh(client, first_token)).json()

    headers = {"Authorization": f"Bearer {pair['access_token']}"}
    assert (await client.get("/users/me", headers=headers)).is_success
    assert pair["refresh_token"] != first_token
    assert (await refresh(client, pair["refresh_token"])).is_success


async def test_using_a_token_twice_ends_the_session_for_everybody(
    client: AsyncClient, first_token: str
) -> None:
    second_token = (await refresh(client, first_token)).json()["refresh_token"]

    replayed = await refresh(client, first_token)
    newest = await refresh(client, second_token)

    assert (replayed.status_code, newest.status_code) == (401, 401)


async def test_logging_out_ends_the_session(
    client: AsyncClient, first_token: str
) -> None:
    body = {"refresh_token": first_token}

    assert (await client.post("/auth/logout", json=body)).status_code == 204
    assert (await refresh(client, first_token)).status_code == 401
    # Logging out twice is not an error.
    assert (await client.post("/auth/logout", json=body)).status_code == 204


async def test_expired_and_unknown_tokens_are_rejected(
    client: AsyncClient, session: AsyncSession, first_token: str
) -> None:
    long_ago = datetime(2026, 1, 1, tzinfo=UTC)
    await session.execute(update(RefreshToken).values(expires_at=long_ago))
    await session.commit()

    assert (await refresh(client, first_token)).status_code == 401
    assert (await refresh(client, "made-up")).status_code == 401


async def test_the_token_itself_is_not_stored(
    session: AsyncSession, first_token: str
) -> None:
    stored = (await session.scalars(select(RefreshToken))).one()

    assert first_token not in (stored.token_hash, repr(stored))
