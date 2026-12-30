"""Tells a system of the store what happens to orders, by sending it requests.

How they are signed follows https://www.standardwebhooks.com, so that receivers can
use a ready-made library to check them.
"""

import base64
import hashlib
import hmac
import time
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from httpx2 import AsyncClient
from pydantic import BaseModel, SecretStr

type EventType = Literal["order_placed", "order_confirmed", "order_cancelled"]


class OrderReference(BaseModel):
    order_id: UUID


class OrderWebhook(BaseModel):
    """Contains only the id. Whoever wants to know more asks the API."""

    type: EventType
    data: OrderReference


def sign(secret: str, message_id: str, timestamp: int, body: bytes) -> str:
    """Prove that the request comes from us, and that nobody has changed it."""
    key = base64.b64decode(secret.removeprefix("whsec_"))
    content = f"{message_id}.{timestamp}.".encode() + body
    signature = hmac.digest(key, content, hashlib.sha256)
    # The version allows a better method later, next to this one.
    return "v1," + base64.b64encode(signature).decode()


class WebhookSender:
    def __init__(self, client: AsyncClient, url: str, secret: SecretStr) -> None:
        self.client = client
        self.url = url
        self.secret = secret

    async def send(self, kind: EventType, order_id: UUID) -> None:
        """Raise an error unless the receiver confirms, so that the job is repeated."""
        body = OrderWebhook(
            type=kind, data=OrderReference(order_id=order_id)
        ).model_dump_json()
        # The same for each attempt. The receiver recognizes repeated messages by it.
        message_id = f"{kind}_{order_id}"
        timestamp = int(time.time())
        signature = sign(
            self.secret.get_secret_value(), message_id, timestamp, body.encode()
        )
        answer = await self.client.post(
            self.url,
            # Not `json=`. What we send must be exactly what we have signed.
            content=body,
            headers={
                "Content-Type": "application/json",
                "webhook-id": message_id,
                "webhook-timestamp": str(timestamp),
                "webhook-signature": signature,
            },
        )
        answer.raise_for_status()


# Never called. FastAPI only shows it in /docs, for those who write a receiver.
documentation = APIRouter()


@documentation.post(
    "order",
    status_code=204,
    responses={"4XX": {"description": "Refused. We will try again later."}},
)
def order_webhook(body: OrderWebhook) -> None:
    """We send this to the address of the store when something happens to an order.

    Any answer with a status from 200 to 299 confirms it. Otherwise, we try again.
    """
