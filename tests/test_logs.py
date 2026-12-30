import asyncio
import json
import logging
import sys
from collections.abc import Awaitable, Callable, Mapping

import pytest
from conftest import FakeMessenger
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient

from shop.catalog.models import ProductVariant
from shop.logs import JSONFormatter, TextFormatter, current_context, log_context
from shop.orders.ports import OrderMessage
from shop.request_log import RequestLog


@pytest.fixture
def record() -> logging.LogRecord:
    return logging.makeLogRecord(
        {"name": "shop", "levelname": "INFO", "msg": "Hi %s", "args": ("Ana",)}
        | {"status": 200}
    )


def test_a_line_contains_the_message_the_context_and_extra_fields(
    record: logging.LogRecord,
) -> None:
    with log_context({"request_id": "abc"}):
        entry = json.loads(JSONFormatter().format(record))
        text = TextFormatter().format(record)

    assert entry.pop("time").endswith("+00:00")
    assert entry == {
        "level": "INFO",
        "logger": "shop",
        "message": "Hi Ana",
        "request_id": "abc",
        "status": 200,
    }
    assert text == "INFO     shop: Hi Ana  request_id=abc status=200"


def test_an_exception_does_not_spread_over_many_lines(
    record: logging.LogRecord,
) -> None:
    try:
        raise ValueError("broken")
    except ValueError:
        record.exc_info = sys.exc_info()

    line = JSONFormatter().format(record)

    assert "\n" not in line
    assert json.loads(line)["exception"].endswith("ValueError: broken")


@pytest.mark.parametrize(
    ("sent", "kept"), [("from-a-proxy", True), ("two words", False), ("x" * 65, False)]
)
async def test_each_answer_has_a_request_id(
    client: AsyncClient, sent: str, kept: bool
) -> None:
    answer = await client.get("/health", headers={"X-Request-ID": sent})

    assert (answer.headers["X-Request-ID"] == sent) is kept
    assert answer.headers["X-Request-ID"]


async def test_requests_at_the_same_time_do_not_mix_their_ids() -> None:
    app = FastAPI()
    both_are_here = asyncio.Barrier(2)

    @app.get("/")
    async def read_context() -> Mapping[str, str]:
        await both_are_here.wait()
        return dict(current_context())

    app.add_middleware(RequestLog)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        answers = await asyncio.gather(
            client.get("/", headers={"X-Request-ID": "one"}),
            client.get("/", headers={"X-Request-ID": "two"}),
        )

    ids = [answer.json() for answer in answers]
    assert ids == [{"request_id": "one"}, {"request_id": "two"}]


async def test_a_failed_request_is_logged_as_500(
    caplog: pytest.LogCaptureFixture,
    app: FastAPI,
) -> None:
    @app.get("/broken")
    async def broken() -> None:
        raise RuntimeError

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with caplog.at_level(logging.INFO, logger="shop.request_log"):
            await client.get("/broken")

    [record] = [each for each in caplog.records if each.name == "shop.request_log"]
    assert record.getMessage() == "GET /broken"
    assert vars(record)["status"] == 500


async def test_the_id_of_the_request_reaches_the_job(
    client: AsyncClient,
    customer: dict[str, str],
    shirt: ProductVariant,
    messenger: FakeMessenger,
    do_jobs: Callable[[], Awaitable[int]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contexts = []

    async def remember(message: OrderMessage) -> None:
        contexts.append(dict(current_context()))

    monkeypatch.setattr(messenger, "order_placed", remember)
    item = {"variant_id": str(shirt.id)}
    await client.post("/cart/items", json=item, headers=customer)
    await client.post("/orders", headers=customer | {"X-Request-ID": "my-order"})
    # A process that knows nothing about the request.
    with log_context({"request_id": "relay"}):
        await do_jobs()

    [context] = contexts
    assert context["request_id"] == "my-order"
    assert context["job"] == "announce_order"
