from collections.abc import MutableMapping
from typing import Any

from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient

from shop.catalog.models import ProductVariant
from shop.orders.ports import OrderMessage


async def test_the_answer_comes_before_the_emails(
    app: FastAPI, client: AsyncClient, customer: dict[str, str], shirt: ProductVariant
) -> None:
    happened: list[str] = []

    class Messenger:
        async def order_placed(self, message: OrderMessage) -> None:
            happened.append("emails")

    # Between the server and the application, ASGI messages travel in both directions.
    # This listens for the last one of the answer.
    async def listening_app(scope: Any, receive: Any, send: Any) -> None:
        async def listening_send(message: MutableMapping[str, Any]) -> None:
            await send(message)
            if message["type"] == "http.response.body":
                happened.append("answer")

        await app(scope, receive, listening_send)

    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    app.state.order_messenger = Messenger()

    transport = ASGITransport(app=listening_app)
    async with AsyncClient(transport=transport, base_url="http://test") as listener:
        await listener.post("/orders", headers=customer)

    assert happened == ["answer", "emails"]
