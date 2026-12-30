from uuid import UUID, uuid7

import pytest
from taskiq import InMemoryBroker

from shop.jobs import JobQueue, create_scheduler
from shop.orders.events import OrderPlaced


async def test_an_event_becomes_a_job(monkeypatch: pytest.MonkeyPatch) -> None:
    announced: list[UUID] = []

    async def announce(event: OrderPlaced, *resources: object) -> None:
        announced.append(event.order_id)

    monkeypatch.setattr("shop.jobs.announce_order", announce)
    broker = InMemoryBroker(await_inplace=True)
    broker.state.update(sessions=None, messenger=None, webhooks=None)
    order_id = uuid7()

    await JobQueue(broker).publish(OrderPlaced(order_id))

    # On its way, the id was JSON. It arrives as a UUID again, thanks to the type hint.
    assert announced == [order_id]


async def test_expired_orders_are_looked_for_every_minute() -> None:
    scheduler = create_scheduler()
    [_, timetable] = scheduler.sources
    await timetable.startup()

    [schedule] = await timetable.get_schedules()

    assert (schedule.task_name, schedule.cron) == ("cancel_expired_orders", "* * * * *")
