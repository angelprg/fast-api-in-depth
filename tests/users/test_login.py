from datetime import UTC, datetime, timedelta
from uuid import uuid7

import jwt
import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient, Response

from shop.config import Settings

ANA = {"email": "ana@example.com", "password": "correct horse battery"}


@pytest.fixture(autouse=True)
async def ana(client: AsyncClient) -> str:
    """Registers Ana and returns her id."""
    user_id: str = (await client.post("/users", json=ANA)).json()["id"]
    return user_id


async def log_in(client: AsyncClient, email: str, password: str) -> Response:
    form = {"username": email, "password": password}
    return await client.post("/auth/token", data=form)


async def read_me(client: AsyncClient, token: str) -> Response:
    return await client.get("/users/me", headers={"Authorization": f"Bearer {token}"})


async def test_a_token_identifies_its_owner(client: AsyncClient) -> None:
    login = await log_in(client, "Ana@Example.com", ANA["password"])

    me = await read_me(client, login.json()["access_token"])

    assert login.json()["expires_in"] == 900
    assert me.json()["email"] == ANA["email"]


async def test_a_wrong_password_and_an_unknown_address_look_the_same(
    client: AsyncClient,
) -> None:
    wrong_password = await log_in(client, ANA["email"], "wrong")
    unknown_address = await log_in(client, "bob@example.com", ANA["password"])

    assert wrong_password.status_code == unknown_address.status_code == 401
    assert wrong_password.json() == unknown_address.json()


async def test_without_a_token_the_answer_says_how_to_log_in(
    client: AsyncClient,
) -> None:
    response = await client.get("/users/me")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_forged_and_outdated_tokens_are_rejected(
    app: FastAPI, client: AsyncClient, ana: str
) -> None:
    settings: Settings = app.state.settings
    secret = settings.jwt_secret.get_secret_value()
    later = datetime.now(UTC) + timedelta(minutes=5)
    valid = {"sub": ana, "exp": later}
    bad_tokens = {
        "signed with another secret": jwt.encode(valid, "x" * 32, "HS256"),
        "not signed": jwt.encode(valid, None, "none"),
        "expired": jwt.encode(valid | {"exp": datetime(2026, 1, 1)}, secret, "HS256"),
        "never expires": jwt.encode({"sub": ana}, secret, "HS256"),
        "deleted user": jwt.encode(valid | {"sub": str(uuid7())}, secret, "HS256"),
        "nonsense": "abc",
    }

    statuses = {
        name: (await read_me(client, token)).status_code
        for name, token in bad_tokens.items()
    }

    assert statuses == dict.fromkeys(bad_tokens, 401)
    assert (await read_me(client, jwt.encode(valid, secret, "HS256"))).is_success
