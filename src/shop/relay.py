"""Carries events from the outbox to the queue, in a process of its own.

Run it with `python -m shop.relay`.
"""

import asyncio
import logging

from shop.config import Settings
from shop.database import create_engine, create_sessions
from shop.jobs import JobQueue, create_broker
from shop.orders.outbox import publish_saved_events

logger = logging.getLogger(__name__)

PAUSE_IN_SECONDS = 0.5


async def run(settings: Settings) -> None:
    sessions = create_sessions(create_engine(settings))
    queue = JobQueue(create_broker(settings))
    while True:
        try:
            count = await publish_saved_events(sessions, queue)
        # Whatever it is, the events are still in the table. Try again.
        except Exception:
            logger.exception("The events could not be published")
            count = 0
        if count == 0:
            await asyncio.sleep(PAUSE_IN_SECONDS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run(Settings()))
