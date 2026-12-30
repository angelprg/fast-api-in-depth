import asyncio

from fastapi import FastAPI
from httpx2 import AsyncClient

from shop.catalog.models import ProductVariant
from shop.orders.events import Event
from shop.orders.outbox import publish_saved_events


class SlowPublisher:
    def __init__(self) -> None:
        self.is_waiting = asyncio.Event()
        self.may_continue = asyncio.Event()

    async def publish(self, event: Event) -> None:
        self.is_waiting.set()
        await self.may_continue.wait()


async def test_two_relays_do_not_publish_the_same_event(
    app: FastAPI, client: AsyncClient, customer: dict[str, str], shirt: ProductVariant
) -> None:
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    await client.post("/orders", headers=customer)
    publisher = SlowPublisher()

    first = asyncio.create_task(publish_saved_events(app.state.sessions, publisher))
    await publisher.is_waiting.wait()
    # The first relay is busy with the event. The second neither waits nor takes it.
    async with asyncio.timeout(2):
        assert await publish_saved_events(app.state.sessions, publisher) == 0
    publisher.may_continue.set()

    assert await first == 1
