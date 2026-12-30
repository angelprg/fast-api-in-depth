import asyncio

import async_primer
import deadlock
import email_clients
import endpoint_threads
import isolation_levels
import task_groups
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncEngine


def test_awaiting_in_sequence_finishes_one_before_starting_the_next() -> None:
    log: list[str] = []
    asyncio.run(async_primer.one_after_another(log))
    assert log == ["A starts", "A ends", "B starts", "B ends"]


def test_tasks_overlap_while_they_wait() -> None:
    log: list[str] = []
    asyncio.run(async_primer.at_the_same_time(log))
    assert log[:2] == ["A starts", "B starts"]


def test_a_blocking_call_keeps_other_tasks_from_starting() -> None:
    log: list[str] = []
    asyncio.run(async_primer.at_the_same_time_but_blocking(log))
    assert log == ["A starts", "A ends", "B starts", "B ends"]


def test_a_plain_def_endpoint_runs_outside_the_event_loop_thread() -> None:
    # Inside `with`, the client keeps one event loop for all requests.
    with TestClient(endpoint_threads.app) as client:
        event_loop = client.get("/async-def").json()

        assert client.get("/async-def").json() == event_loop
        assert client.get("/def").json() != event_loop


async def test_threads_and_async_clients_both_send_at_the_same_time() -> None:
    for send in [email_clients.in_a_thread, email_clients.with_an_async_client]:
        # One after the other, four emails would take at least 0.4 seconds.
        assert await email_clients.measure(send, emails=4, delay=0.1) < 0.3


async def test_only_a_task_group_stops_the_others_when_one_fails() -> None:
    gathered: list[str] = []
    grouped: list[str] = []
    await task_groups.with_gather(gathered)
    await task_groups.with_task_group(grouped)

    assert gathered == ["we handle the error of A", "B finishes"]
    assert grouped == ["B is cancelled", "we handle the error of A"]


async def test_locking_in_the_same_order_prevents_a_deadlock(
    engine: AsyncEngine,
) -> None:
    crossed = await deadlock.main(engine, "AB", "BA")
    same = await deadlock.main(engine, "AB", "AB")

    assert sum("deadlock detected" in result for result in crossed) == 1
    assert same == ["Ana succeeds", "Ben succeeds"]


async def test_only_serializable_transactions_keep_the_rule(
    engine: AsyncEngine,
) -> None:
    orders = [
        (await isolation_levels.main(engine, level))[0]
        for level in isolation_levels.LEVELS
    ]

    assert orders == [4, 4, 3]
