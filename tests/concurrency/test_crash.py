import asyncio
from uuid import UUID

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient
from mail_server import MailServer
from pydantic import RedisDsn
from redis.asyncio import Redis

from concurrency.processes import (
    free_port,
    running_api,
    running_scheduler,
    running_worker,
)
from shop.catalog.models import ProductVariant
from shop.config import Settings
from shop.jobs import JobQueue, create_broker
from shop.orders.events import OrderPlaced


@pytest.fixture
def environment(app: FastAPI) -> dict[str, str]:
    """Other processes get the same settings as the application in this one."""
    settings: Settings = app.state.settings
    return {
        "SHOP_DATABASE_URL": str(settings.database_url),
        "SHOP_REDIS_URL": str(settings.redis_url),
        "SHOP_JWT_SECRET": settings.jwt_secret.get_secret_value(),
    }


async def until_messages_arrive(
    mail_server: MailServer, count: int, seconds: float = 10
) -> None:
    async with asyncio.timeout(seconds):
        # The mail server runs in threads, which cannot set an `asyncio.Event`.
        while len(mail_server.messages) < count:  # noqa: ASYNC110
            await asyncio.sleep(0.05)


async def test_the_store_hears_about_an_order_despite_a_crash(
    environment: dict[str, str], customer: dict[str, str], shirt: ProductVariant
) -> None:
    with running_api(environment) as (api, url):
        async with AsyncClient(base_url=url, headers=customer) as client:
            item = {"variant_id": str(shirt.id)}
            await client.post("/cart/items", json=item)
            assert (await client.post("/orders")).status_code == 201
        # Like a power failure: the process gets no chance to finish anything.
        api.kill()

    # No worker was running so far. The API is gone, and the job is still there.
    with MailServer() as mail_server:
        environment["SHOP_SMTP_PORT"] = str(mail_server.port)
        with running_worker(environment):
            await until_messages_arrive(mail_server, 2)


async def test_an_unreachable_mail_server_only_delays_the_emails(
    environment: dict[str, str],
    client: AsyncClient,
    customer: dict[str, str],
    shirt: ProductVariant,
    redis: Redis,
) -> None:
    port = free_port()
    environment |= {"SHOP_SMTP_PORT": str(port), "SHOP_JOB_RETRY_DELAY": "PT0.1S"}
    # The application of this test does its jobs at once, so we add one for the worker.
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    order = (await client.post("/orders", headers=customer)).json()
    redis_url = RedisDsn(environment["SHOP_REDIS_URL"])
    broker = create_broker(Settings(_env_file=None, redis_url=redis_url))
    await JobQueue(broker).publish(OrderPlaced(UUID(order["id"])))
    await broker.shutdown()

    with running_worker(environment), running_scheduler(environment):
        async with asyncio.timeout(10):
            while not await redis.keys("schedule:data:*"):  # noqa: ASYNC110
                await asyncio.sleep(0.05)
        # The first attempt has failed. Now the mail server comes back.
        with MailServer(port=port) as mail_server:
            await until_messages_arrive(mail_server, 2)


@pytest.mark.xfail(strict=True, reason="Order and job are two writes. See step 66.")
async def test_the_store_hears_about_an_order_despite_a_broken_queue(
    app: FastAPI,
    environment: dict[str, str],
    client: AsyncClient,
    customer: dict[str, str],
    shirt: ProductVariant,
) -> None:
    # Nobody listens on port 1, so this is what a Redis that is down looks like.
    nowhere = Settings(_env_file=None, redis_url=RedisDsn("redis://127.0.0.1:1/0"))
    app.state.event_publisher = JobQueue(create_broker(nowhere))

    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    assert (await client.post("/orders", headers=customer)).status_code == 201

    # Redis is back, and everything works again.
    with MailServer() as mail_server:
        environment["SHOP_SMTP_PORT"] = str(mail_server.port)
        with running_worker(environment):
            await until_messages_arrive(mail_server, 2, seconds=4)
