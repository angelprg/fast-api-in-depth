"""Measures how much work is waiting. The relay runs this next to its own work."""

import asyncio
import logging
from collections.abc import Iterable

from opentelemetry.metrics import CallbackOptions, Meter, Observation
from redis.asyncio import Redis

from shop.database import SessionFactory
from shop.orders.events import Event
from shop.orders.outbox import age_of_oldest_event
from shop.retries import FAILED_JOBS
from shop.telemetry import meter

logger = logging.getLogger(__name__)

PAUSE_IN_SECONDS = 5


class Backlog:
    def __init__(
        self, sessions: SessionFactory, redis: Redis, meter: Meter = meter
    ) -> None:
        self.sessions = sessions
        self.redis = redis
        # Unknown until we have looked. An old number would be worse than none: if we
        # can no longer look, the chart has to show a gap, and not a calm line.
        self.outbox_age: float | None = None
        self.jobs: dict[str, int] = {}
        # Gauges ask us whenever the numbers are sent.
        meter.create_observable_gauge(
            "shop.outbox.age",
            callbacks=[self.observe_outbox],
            unit="s",
            description="How long the oldest event has been waiting for the relay",
        )
        meter.create_observable_gauge(
            "shop.jobs",
            callbacks=[self.observe_jobs],
            description="Jobs that wait, are being done, or have failed for good",
        )

    def observe_outbox(self, options: CallbackOptions) -> Iterable[Observation]:
        if self.outbox_age is not None:
            yield Observation(self.outbox_age)

    def observe_jobs(self, options: CallbackOptions) -> Iterable[Observation]:
        for state, count in self.jobs.items():
            yield Observation(count, {"state": state})

    async def measure(self) -> None:
        async with self.sessions() as session:
            self.outbox_age = await age_of_oldest_event(session)
        # The queue belongs to one group of consumers: the workers.
        [workers] = await self.redis.xinfo_groups("jobs")
        self.jobs = {
            "waiting": workers["lag"] or 0,
            "running": workers["pending"],
            "failed": await self.redis.xlen(FAILED_JOBS),
        }

    async def keep_measuring(self) -> None:
        while True:
            try:
                await self.measure()
            except Exception:
                logger.exception("The waiting work could not be measured")
                self.outbox_age = None
                self.jobs = {}
            await asyncio.sleep(PAUSE_IN_SECONDS)


class EventCounter:
    """An `EventPublisher` that only counts what happens in the shop."""

    def __init__(self, meter: Meter = meter) -> None:
        self.events = meter.create_counter(
            "shop.order.events", description="Orders placed, confirmed and cancelled"
        )
        # Charts show how much a counter has grown. If it appeared with the first order,
        # that one would be the start, and not growth.
        for kind in ("order_placed", "order_confirmed", "order_cancelled"):
            self.events.add(0, {"kind": kind})

    async def publish(self, event: Event) -> None:
        self.events.add(1, {"kind": event.kind})
