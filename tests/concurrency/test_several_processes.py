import asyncio

import pytest
from httpx2 import AsyncClient, Limits
from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import AsyncEngine

from concurrency.processes import running_api

PROCESSES = 2
POOL_SIZE = 3

COUNT_CONNECTIONS = text(
    "SELECT count(*) FROM pg_stat_activity"
    " WHERE datname = current_database() AND application_name = 'shop api'"
)


@pytest.mark.usefixtures("app")
async def test_two_processes_behave_like_one(
    engine: AsyncEngine, test_database_url: URL, test_redis_url: str
) -> None:
    environment = {
        "WEB_CONCURRENCY": str(PROCESSES),
        "SHOP_DATABASE_URL": test_database_url.render_as_string(False),
        "SHOP_DATABASE_POOL_SIZE": str(POOL_SIZE),
        "SHOP_REDIS_URL": test_redis_url,
        "SHOP_CACHE_URL": test_redis_url,
        "SHOP_JWT_SECRET": "only-for-this-test-and-long-enough",
    }
    # Without connections that stay open, any of the processes can get each request.
    limits = Limits(max_keepalive_connections=0)
    with running_api(environment) as (_, url):
        async with AsyncClient(base_url=url, limits=limits) as client:
            person = {"email": "ana@example.com", "password": "correct horse battery"}
            await client.post("/users", json=person)
            form = {"username": person["email"], "password": person["password"]}
            tokens = (await client.post("/auth/token", data=form)).json()
            header = {"Authorization": f"Bearer {tokens['access_token']}"}

            async with engine.connect() as connection, asyncio.timeout(10):
                # The operating system decides who gets a request. So ask until more
                # connections are open than one process may have: then both have worked.
                connections = 0
                while connections <= POOL_SIZE:
                    async with asyncio.TaskGroup() as group:
                        requests = [
                            group.create_task(client.get("/users/me", headers=header))
                            for _ in range(60)
                        ]
                    assert {each.result().status_code for each in requests} == {200}
                    connections = await connection.scalar(COUNT_CONNECTIONS) or 0
                    await connection.rollback()

    assert connections <= PROCESSES * POOL_SIZE
