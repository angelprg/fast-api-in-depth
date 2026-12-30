import asyncio
import socket

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient
from mail_server import MailServer

from concurrency.processes import running_api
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


@pytest.mark.xfail(strict=True, reason="The task dies with the API. See step 62.")
async def test_the_store_hears_about_an_order_despite_a_crash(
    environment: dict[str, str], customer: dict[str, str], shirt: ProductVariant
) -> None:
    # It accepts connections, but never says a word. The API waits for its greeting.
    with socket.create_server(("127.0.0.1", 0)) as silent_mail_server:
        port: int = silent_mail_server.getsockname()[1]
        environment["SHOP_SMTP_PORT"] = str(port)
        with running_api(environment) as (api, url):
            async with AsyncClient(base_url=url, headers=customer) as client:
                item = {"variant_id": str(shirt.id)}
                await client.post("/cart/items", json=item)
                assert (await client.post("/orders")).status_code == 201
            # Like a power failure: the process gets no chance to finish anything.
            api.kill()

    # Everything is working again.
    with MailServer(port=port) as mail_server, running_api(environment):
        async with asyncio.timeout(2):
            # The mail server runs in threads, which cannot set an `asyncio.Event`.
            while len(mail_server.messages) < 2:  # noqa: ASYNC110
                await asyncio.sleep(0.05)
