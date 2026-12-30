"""Carries events from the outbox to those who are interested, in a process of its own.

Run it with `python -m shop.relay`.
"""

import asyncio
import contextlib
import logging

from redis.asyncio import Redis

from shop.backlog import Backlog, EventCounter
from shop.config import Settings
from shop.database import SessionFactory, create_engine, create_sessions
from shop.jobs import JobQueue, create_broker
from shop.logs import configure_logging
from shop.orders.events import Event
from shop.orders.live import LiveUpdates
from shop.orders.outbox import publish_saved_events
from shop.orders.ports import EventPublisher
from shop.shutdown import STOP_SIGNALS
from shop.telemetry import start_telemetry

logger = logging.getLogger(__name__)

PAUSE_IN_SECONDS = 0.5


class Everybody:
    """An `EventPublisher` that passes events on to several others."""

    def __init__(self, *publishers: EventPublisher) -> None:
        self.publishers = publishers

    async def publish(self, event: Event) -> None:
        for publisher in self.publishers:
            await publisher.publish(event)


async def run(settings: Settings) -> None:
    sessions = create_sessions(create_engine(settings, "relay"))
    redis = Redis.from_url(
        str(settings.redis_url), socket_connect_timeout=1, socket_timeout=1
    )
    everybody = Everybody(
        LiveUpdates(redis), JobQueue(create_broker(settings)), EventCounter()
    )
    # Without this, both signals would end the process at once, wherever it is.
    stop = asyncio.Event()
    for number in STOP_SIGNALS:
        asyncio.get_running_loop().add_signal_handler(number, stop.set)

    async with asyncio.TaskGroup() as tasks:
        measuring = tasks.create_task(Backlog(sessions, redis).keep_measuring())
        await keep_publishing(sessions, everybody, stop)
        measuring.cancel()
    logger.info("Stopped")


async def keep_publishing(
    sessions: SessionFactory, publisher: EventPublisher, stop: asyncio.Event
) -> None:
    """Runs until somebody sets `stop`, but always finishes what it has started."""
    while not stop.is_set():
        try:
            count = await publish_saved_events(sessions, publisher)
        # Whatever it is, the events are still in the table. Try again.
        except Exception:
            logger.exception("The events could not be published")
            count = 0
        if count == 0:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), PAUSE_IN_SECONDS)


if __name__ == "__main__":
    settings = Settings()
    configure_logging(settings)
    start_telemetry(settings, "relay")
    asyncio.run(run(settings))
