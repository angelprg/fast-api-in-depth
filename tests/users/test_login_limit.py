import pytest
from conftest import build_app
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncConnection

from shop.users.login_limit import MAX_ATTEMPTS, WINDOW_SECONDS, LoginLimiter

ANA = {"email": "ana@example.com", "password": "correct horse battery"}


@pytest.fixture(autouse=True)
async def ana(client: AsyncClient) -> None:
    await client.post("/users", json=ANA)


async def log_in(
    client: AsyncClient, password: str = "wrong", email: str = ANA["email"]
) -> Response:
    form = {"username": email, "password": password}
    return await client.post("/auth/token", data=form)


async def test_guessing_stops_after_a_few_attempts(client: AsyncClient) -> None:
    statuses = [(await log_in(client)).status_code for _ in range(MAX_ATTEMPTS)]
    # Even the right password is refused now. Otherwise guessing could go on.
    blocked = await log_in(client, ANA["password"])

    assert statuses == [401] * MAX_ATTEMPTS
    assert blocked.status_code == 429
    assert 0 < int(blocked.headers["Retry-After"]) <= WINDOW_SECONDS


async def test_other_accounts_are_not_affected(client: AsyncClient) -> None:
    for _ in range(MAX_ATTEMPTS + 1):
        await log_in(client, email="bob@example.com")

    assert (await log_in(client, ANA["password"])).status_code == 200


async def test_a_successful_login_starts_the_count_again(client: AsyncClient) -> None:
    for _ in range(3):
        for _ in range(MAX_ATTEMPTS - 1):
            await log_in(client)
        assert (await log_in(client, ANA["password"])).status_code == 200


async def test_the_limit_ends_after_a_while(app: FastAPI, client: AsyncClient) -> None:
    now = 1000.0
    app.state.login_limiter = LoginLimiter(clock=lambda: now)
    for _ in range(MAX_ATTEMPTS + 1):
        await log_in(client)

    now += WINDOW_SECONDS

    assert (await log_in(client, ANA["password"])).status_code == 200


@pytest.mark.xfail(strict=True, reason="Each process counts alone. Step 36 fixes this.")
async def test_the_limit_holds_across_two_processes(
    client: AsyncClient, connection: AsyncConnection
) -> None:
    # Two applications that share a database, like two processes behind one address.
    transport = ASGITransport(app=build_app(connection))
    async with AsyncClient(transport=transport, base_url="http://test") as second:
        for _ in range(MAX_ATTEMPTS):
            await log_in(client)

        assert (await log_in(second)).status_code == 429
