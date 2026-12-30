import asyncio
import signal

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient

from concurrency.processes import running, running_api
from concurrency.test_outbox import SlowPublisher
from shop.catalog.models import ProductVariant
from shop.relay import keep_publishing


@pytest.fixture
async def order_url(
    client: AsyncClient, customer: dict[str, str], shirt: ProductVariant
) -> str:
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    order = await client.post("/orders", headers=customer)
    return f"/orders/{order.json()['id']}"


@pytest.mark.usefixtures("order_url")
async def test_the_relay_finishes_what_it_has_started(app: FastAPI) -> None:
    publisher = SlowPublisher()
    stop = asyncio.Event()
    relay = asyncio.create_task(keep_publishing(app.state.sessions, publisher, stop))
    async with asyncio.timeout(5):
        await publisher.is_waiting.wait()
        stop.set()
        # It has been asked to stop, but is in the middle of an event.
        await asyncio.sleep(0.05)
        assert not relay.done()
        publisher.may_continue.set()
        await relay


async def test_the_relay_process_stops_when_asked(environment: dict[str, str]) -> None:
    with running("shop.relay", environment=environment) as process:
        # A process that is still starting does not handle the signal yet.
        await asyncio.sleep(2)
        process.send_signal(signal.SIGTERM)

        # A negative number would mean that the signal has ended it.
        assert await asyncio.to_thread(process.wait, 5) == 0


@pytest.mark.parametrize("processes", ["1", "2"])
async def test_streams_end_when_the_api_has_to_stop(
    environment: dict[str, str],
    customer: dict[str, str],
    order_url: str,
    processes: str,
) -> None:
    environment["WEB_CONCURRENCY"] = processes
    with running_api(environment) as (process, url):
        async with (
            AsyncClient(base_url=url) as client,
            client.stream("GET", f"{order_url}/events", headers=customer) as stream,
        ):
            lines = stream.aiter_lines()
            assert "pending" in await anext(lines)
            process.send_signal(signal.SIGTERM)

            # If the connection was cut, this would raise an error.
            async with asyncio.timeout(5):
                async for _ in lines:
                    pass
        # With one process, Uvicorn ends with the signal itself, after cleaning up.
        code = await asyncio.to_thread(process.wait, 5)
        assert code in {0, -signal.SIGTERM}
