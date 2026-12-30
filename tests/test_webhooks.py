import base64
import time
from collections.abc import AsyncIterator
from uuid import uuid7

import pytest
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient, HTTPStatusError
from pydantic import SecretStr, ValidationError
from webhook_receiver import create_receiver

from shop.config import Settings
from shop.main import create_app
from shop.notifications.webhooks import WebhookSender, sign

SECRET = "whsec_" + base64.b64encode(b"only for the tests, not real").decode()
OTHER_SECRET = "whsec_" + base64.b64encode(b"somebody else is guessing").decode()
URL = "http://store.test/webhooks"


@pytest.fixture
def receiver() -> FastAPI:
    return create_receiver(SECRET)


@pytest.fixture
async def http(receiver: FastAPI) -> AsyncIterator[AsyncClient]:
    """Every request goes to the receiver, whatever the address says."""
    async with AsyncClient(transport=ASGITransport(app=receiver)) as client:
        yield client


def test_the_signature_is_the_one_from_the_specification() -> None:
    # Calculated by the official library, `standardwebhooks`.
    expected = "v1,vsjMf/TatbAGzwcGGkTy60ibRZZAvnuR5ITjuRU+SpQ="

    assert sign(SECRET, "msg_1", 1_800_000_000, b'{"a": 1}') == expected


async def test_the_receiver_accepts_our_message_once(
    receiver: FastAPI, http: AsyncClient
) -> None:
    sender = WebhookSender(http, URL, SecretStr(SECRET))
    order_id = uuid7()

    await sender.send("order_confirmed", order_id)
    await sender.send("order_confirmed", order_id)

    [body] = receiver.state.received.values()
    expected = f'{{"type":"order_confirmed","data":{{"order_id":"{order_id}"}}}}'
    assert body.decode() == expected


async def test_a_refused_message_is_an_error(http: AsyncClient) -> None:
    sender = WebhookSender(http, URL, SecretStr(OTHER_SECRET))

    # The job fails with it, and is repeated later.
    with pytest.raises(HTTPStatusError, match="401"):
        await sender.send("order_placed", uuid7())


@pytest.mark.parametrize(
    ("age", "body", "status"),
    [(0, b"{}", 204), (600, b"{}", 401), (0, b'{"changed": 1}', 401)],
)
async def test_old_and_changed_messages_are_refused(
    http: AsyncClient, age: int, body: bytes, status: int
) -> None:
    timestamp = int(time.time()) - age
    headers = {
        "webhook-id": "msg_1",
        "webhook-timestamp": str(timestamp),
        "webhook-signature": sign(SECRET, "msg_1", timestamp, b"{}"),
    }

    assert (await http.post(URL, content=body, headers=headers)).status_code == status


@pytest.mark.parametrize("secret", [None, "whsec_short", "whsec_%%%", "no-prefix"])
def test_mistakes_in_the_settings_are_found_at_startup(secret: str | None) -> None:
    values = {"webhook_url": URL, "webhook_secret": secret}

    with pytest.raises(ValidationError, match="webhook|WEBHOOK"):
        Settings.model_validate(values)


def test_the_documentation_contains_the_webhook() -> None:
    schema = create_app(Settings(_env_file=None)).openapi()

    assert schema["webhooks"]["order"]["post"]["summary"] == "Order Webhook"
