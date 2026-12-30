from collections.abc import Awaitable, Callable, Iterator

import pytest
from conftest import FakeMessenger
from httpx2 import AsyncClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from shop.catalog.models import ProductVariant
from shop.orders.ports import OrderMessage


@pytest.fixture(scope="module")
def exporter() -> InMemorySpanExporter:
    """OpenTelemetry allows to set the provider only once per process."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return exporter


@pytest.fixture
def spans(exporter: InMemorySpanExporter) -> Iterator[InMemorySpanExporter]:
    yield exporter
    exporter.clear()


async def test_an_order_is_one_trace_through_all_processes(
    spans: InMemorySpanExporter,
    client: AsyncClient,
    customer: dict[str, str],
    shirt: ProductVariant,
    messenger: FakeMessenger,
    do_jobs: Callable[[], Awaitable[int]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fail(message: OrderMessage) -> None:
        raise ConnectionError("no answer")

    monkeypatch.setattr(messenger, "order_placed", fail)
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    await client.post("/orders", headers=customer)
    await do_jobs()

    by_name = {span.name: span for span in spans.get_finished_spans()}
    published, job = by_name["publish order_placed"], by_name["job announce_order"]
    request = by_name["POST /orders"]
    assert request.context and published.context and job.context
    assert published.context.trace_id == request.context.trace_id
    assert job.context.trace_id == request.context.trace_id
    assert job.parent and job.parent.span_id == published.context.span_id
    assert job.status.status_code is trace.StatusCode.ERROR
    assert job.events[0].name == "exception"


async def test_health_checks_are_not_recorded(
    spans: InMemorySpanExporter, client: AsyncClient
) -> None:
    await client.get("/health")
    await client.get("/categories")

    names = {span.name for span in spans.get_finished_spans()}
    assert "GET /categories" in names
    assert "GET /health" not in names
