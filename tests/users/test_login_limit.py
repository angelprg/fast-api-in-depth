from collections.abc import Callable

import pytest
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient, Response
from redis.asyncio import Redis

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


async def test_the_limit_ends_when_redis_deletes_the_counter(
    client: AsyncClient, redis: Redis
) -> None:
    for _ in range(MAX_ATTEMPTS + 1):
        await log_in(client)
    [counter] = await redis.keys("login-attempts:*")
    assert 0 < await redis.ttl(counter) <= WINDOW_SECONDS

    await redis.expire(counter, 0)

    assert (await log_in(client, ANA["password"])).status_code == 200


async def test_the_limit_holds_across_two_processes(
    client: AsyncClient, build_app: Callable[[], FastAPI]
) -> None:
    transport = ASGITransport(app=build_app())
    async with AsyncClient(transport=transport, base_url="http://test") as second:
        for _ in range(MAX_ATTEMPTS):
            await log_in(client)

        assert (await log_in(second)).status_code == 429


async def test_people_can_log_in_while_redis_is_down(
    app: FastAPI, client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    # Nothing listens on port 1.
    app.state.login_limiter = LoginLimiter(Redis.from_url("redis://127.0.0.1:1"))

    assert (await log_in(client, ANA["password"])).status_code == 200
    assert "Cannot count login attempts" in caplog.text
