import asyncio
import json
from uuid import uuid7

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient, Response
from taskiq import InMemoryBroker

from shop.catalog.models import ProductVariant
from shop.jobs import JobQueue
from shop.orders.live import LiveUpdates
from shop.orders.outbox import publish_saved_events
from shop.relay import Everybody


@pytest.fixture
async def order_url(
    client: AsyncClient, customer: dict[str, str], shirt: ProductVariant
) -> str:
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    order = await client.post("/orders", headers=customer)
    return f"/orders/{order.json()['id']}"


def statuses(stream: Response) -> list[str]:
    lines = [line for line in stream.text.splitlines() if line.startswith("data:")]
    return [json.loads(line.removeprefix("data:"))["status"] for line in lines]


@pytest.mark.usefixtures("everybody_is_staff")
@pytest.mark.parametrize(
    ("action", "result"), [("confirm", "confirmed"), ("cancel", "cancelled")]
)
async def test_a_customer_sees_the_decision_at_once(
    app: FastAPI,
    client: AsyncClient,
    customer: dict[str, str],
    order_url: str,
    action: str,
    result: str,
) -> None:
    updates: LiveUpdates = app.state.live_updates
    pool = app.state.sessions.kw["bind"].pool
    # The test client returns when the stream ends, so it has to wait in a task.
    stream = asyncio.create_task(client.get(f"{order_url}/events", headers=customer))
    async with asyncio.timeout(5):
        # Until somebody is watching, and no longer occupies a database connection.
        while not updates.watchers or pool.checkedout():  # noqa: ASYNC110
            await asyncio.sleep(0.01)

        await client.post(f"{order_url}/{action}", headers=customer)
        everybody = Everybody(updates, JobQueue(InMemoryBroker()))
        await publish_saved_events(app.state.sessions, everybody)

        # Ends by itself, because nothing else can happen to the order.
        answer = await stream

    assert answer.headers["Content-Type"].startswith("text/event-stream")
    assert statuses(answer)[-1] == result
    assert not updates.watchers


async def test_strangers_cannot_watch_an_order(
    client: AsyncClient, customer: dict[str, str], order_url: str
) -> None:
    unknown = await client.get(f"/orders/{uuid7()}/events", headers=customer)

    assert unknown.status_code == 404
    assert (await client.get(f"{order_url}/events")).status_code == 401
