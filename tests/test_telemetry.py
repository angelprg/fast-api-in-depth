from collections.abc import Mapping
from uuid import uuid7

import pytest
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import (
    InMemoryMetricReader,
    MetricsData,
    NumberDataPoint,
)
from redis.asyncio import Redis
from redis.exceptions import ResponseError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from taskiq import InMemoryBroker

from shop.backlog import Backlog, EventCounter
from shop.orders.events import OrderConfirmed, OrderPlaced
from shop.orders.outbox import save_events
from shop.telemetry import JobMetrics


class Measurements:
    """Collects in memory what would be sent to the monitoring system."""

    def __init__(self) -> None:
        self.reader = InMemoryMetricReader()
        self.provider = MeterProvider([self.reader])
        self.meter = self.provider.get_meter("test")

    def read(self, name: str) -> list[tuple[Mapping[str, object], float]]:
        """Return labels and value, or labels and count for a histogram."""
        data = self.reader.get_metrics_data()
        return [
            (
                dict(point.attributes or {}),
                point.value if isinstance(point, NumberDataPoint) else point.count,
            )
            for resource in (data or MetricsData([])).resource_metrics
            for scope in resource.scope_metrics
            for metric in scope.metrics
            if metric.name == name
            for point in metric.data.data_points
        ]


@pytest.fixture
def measured() -> Measurements:
    return Measurements()


async def test_requests_are_counted_by_route_and_not_by_address(
    measured: Measurements,
) -> None:
    app = FastAPI(telemetry={"meter_provider": measured.provider})

    @app.get("/products/{product_id}")
    async def read_product(product_id: int) -> None: ...

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for number in range(3):
            await client.get(f"/products/{number}")

    [(labels, count)] = measured.read("http.server.request.duration")
    assert labels["http.route"] == "/products/{product_id}"
    assert count == 3


async def test_jobs_are_measured_with_their_outcome(measured: Measurements) -> None:
    async def job(succeed: bool) -> None:
        if not succeed:
            raise RuntimeError

    broker = InMemoryBroker(await_inplace=True)
    broker.add_middlewares(JobMetrics(measured.meter))
    task = broker.register_task(job, "job")

    for succeed in (True, True, False):
        await task.kiq(succeed)

    points = measured.read("shop.job.duration")
    assert ({"job.name": "job", "outcome": "done"}, 2) in points
    assert ({"job.name": "job", "outcome": "failed"}, 1) in points


async def test_events_are_counted_by_kind(measured: Measurements) -> None:
    counter = EventCounter(measured.meter)

    for event in (OrderPlaced(uuid7()), OrderPlaced(uuid7()), OrderConfirmed(uuid7())):
        await counter.publish(event)

    points = measured.read("shop.order.events")
    assert ({"kind": "order_placed"}, 2) in points
    assert ({"kind": "order_confirmed"}, 1) in points


async def test_waiting_work_is_measured(
    measured: Measurements, session: AsyncSession, redis: Redis
) -> None:
    save_events(session, [OrderPlaced(uuid7())])
    await session.flush()
    await session.execute(
        text("UPDATE outbox SET created_at = now() - interval '1 minute'")
    )
    await redis.xgroup_create("jobs", "taskiq", id="0", mkstream=True)
    for name in ("jobs", "jobs", "failed-jobs"):
        await redis.xadd(name, {"data": "a job"})
    backlog = Backlog(lambda: session, redis, measured.meter)

    await backlog.measure()

    assert measured.read("shop.outbox.age") == [({}, 60)]
    assert measured.read("shop.jobs") == [
        ({"state": "waiting"}, 2),
        ({"state": "running"}, 0),
        ({"state": "failed"}, 1),
    ]


async def test_nothing_is_claimed_before_the_first_look(
    measured: Measurements, session: AsyncSession, redis: Redis
) -> None:
    backlog = Backlog(lambda: session, redis, measured.meter)

    # There is no queue yet, because no worker has ever run.
    with pytest.raises(ResponseError):
        await backlog.measure()

    assert measured.read("shop.jobs") == []
