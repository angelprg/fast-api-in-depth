from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from pydantic import RedisDsn
from redis.asyncio import Redis
from taskiq import AsyncBroker, ScheduledTask, TaskiqMessage, TaskiqResult

from shop.config import Settings
from shop.jobs import create_broker
from shop.retries import MAX_ATTEMPTS, Retries, waiting_time
from shop.retry_failed_jobs import retry_failed_jobs


@pytest.fixture
def settings(redis: Redis, test_redis_url: str) -> Settings:
    return Settings(_env_file=None, redis_url=RedisDsn(test_redis_url))


@pytest.fixture
async def broker(settings: Settings) -> AsyncIterator[AsyncBroker]:
    broker = create_broker(settings)
    yield broker
    await broker.shutdown()


async def messages(redis: Redis, queue: str) -> list[str]:
    # The client could return many shapes, and mypy cannot know which one this is.
    entries = cast("list[tuple[bytes, dict[bytes, bytes]]]", await redis.xrange(queue))
    return [fields[b"data"].decode() for _, fields in entries]


async def fail(broker: AsyncBroker, attempt: int, **labels: object) -> None:
    """Report a failure to the middleware, as a worker does."""
    message = TaskiqMessage(
        task_id="job-1",
        task_name="announce_order",
        labels={"attempt": attempt, **labels},
        args=["some-id"],
        kwargs={},
    )
    error = ConnectionError("no answer")
    result = TaskiqResult[None](
        is_err=True, return_value=None, execution_time=0, error=error
    )
    retries = broker.middlewares[-1]
    assert isinstance(retries, Retries)
    await retries.on_error(message, result, error)


def test_each_wait_is_longer_than_the_one_before() -> None:
    waits = [waiting_time(attempt, timedelta(seconds=5)) for attempt in range(1, 10)]

    assert waits == sorted(waits)
    assert timedelta(seconds=2.5) <= waits[0] <= timedelta(seconds=5)
    assert timedelta(minutes=10) < waits[-1] < timedelta(minutes=22)


async def test_a_failed_job_is_repeated_later(
    broker: AsyncBroker, redis: Redis
) -> None:
    await fail(broker, attempt=1, request_id="r-1", traceparent="00-1-2-01")

    [key] = await redis.keys("schedule:data:*")
    schedule = ScheduledTask.model_validate_json(await redis.get(key) or "")
    assert (schedule.task_id, schedule.args) == ("job-1", ["some-id"])
    assert schedule.labels == {
        "attempt": "2",
        "request_id": "r-1",
        "traceparent": "00-1-2-01",
    }
    assert schedule.time is not None
    assert timedelta(0) < schedule.time - datetime.now(UTC) < timedelta(seconds=5)


async def test_a_job_that_always_fails_is_put_aside(
    broker: AsyncBroker, redis: Redis
) -> None:
    await fail(broker, attempt=MAX_ATTEMPTS)

    assert await redis.keys("schedule:*") == []
    [job] = await messages(redis, "failed-jobs")
    assert "ConnectionError: no answer" in job


async def test_failed_jobs_get_another_chance(
    broker: AsyncBroker, settings: Settings, redis: Redis
) -> None:
    await fail(broker, attempt=MAX_ATTEMPTS)

    assert await retry_failed_jobs(settings) == 1

    assert await messages(redis, "failed-jobs") == []
    [job] = await messages(redis, "jobs")
    assert "job-1" in job
    assert "no answer" not in job


async def test_a_job_with_a_timetable_is_not_repeated(
    broker: AsyncBroker, redis: Redis
) -> None:
    await fail(broker, attempt=1, runs_regularly=True)

    assert await redis.keys("schedule:*") == []
