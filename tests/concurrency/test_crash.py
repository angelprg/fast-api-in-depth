import asyncio

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient
from mail_server import MailServer

from concurrency.processes import running_api, running_worker
from shop.catalog.models import ProductVariant
from shop.config import Settings


@pytest.fixture
def environment(app: FastAPI) -> dict[str, str]:
    """Other processes get the same settings as the application in this one."""
    settings: Settings = app.state.settings
    return {
        "SHOP_DATABASE_URL": str(settings.database_url),
        "SHOP_REDIS_URL": str(settings.redis_url),
        "SHOP_JWT_SECRET": settings.jwt_secret.get_secret_value(),
    }


async def until_messages_arrive(mail_server: MailServer, count: int) -> None:
    async with asyncio.timeout(10):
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
