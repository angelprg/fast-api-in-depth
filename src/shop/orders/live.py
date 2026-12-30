"""Tells browsers what is happening to an order while they are watching.

The processes that change orders are not those that customers are connected to. Redis
connects the two: whoever publishes to a channel reaches all who are listening to it.
"""

import asyncio
import contextlib
import logging
from collections import defaultdict
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from shop.orders.events import Event

logger = logging.getLogger(__name__)

CHANNEL = "order-events"

# Redis forgets a message at once if nobody is listening. So we also look into the
# database from time to time, in case we have missed one.
LOOK_AGAIN_AFTER = timedelta(seconds=30)


class LiveUpdates:
    """One subscription for the whole process, however many customers are watching."""

    def __init__(self, redis: Redis) -> None:
        self.redis = redis
        self.watchers: defaultdict[UUID, set[asyncio.Event]] = defaultdict(set)
        self.is_stopping = False

    def stop(self) -> None:
        """Wake up everybody who is watching, so that their streams can end."""
        self.is_stopping = True
        for watchers in self.watchers.values():
            for watcher in watchers:
                watcher.set()

    async def publish(self, event: Event) -> None:
        """Fulfils the port `EventPublisher`."""
        # Only says that there is something new. What it is, is in the database.
        await self.redis.publish(CHANNEL, str(event.order_id))

    async def _listen(self) -> None:
        while True:
            try:
                async with self.redis.pubsub(ignore_subscribe_messages=True) as pubsub:
                    await pubsub.subscribe(CHANNEL)
                    async for message in pubsub.listen():
                        order_id = UUID(message["data"].decode())
                        # `get`, because `[...]` would create an entry.
                        for watcher in self.watchers.get(order_id, ()):
                            watcher.set()
            except RedisError:
                logger.warning("No live updates, because Redis does not answer")
                await asyncio.sleep(1)

    @asynccontextmanager
    async def listening(self) -> AsyncIterator[None]:
        """Listen in the background until the end of the `async with` block."""
        listener = asyncio.create_task(self._listen())
        try:
            yield
        finally:
            listener.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await listener

    @contextmanager
    def watch(self, order_id: UUID) -> Iterator[Callable[[], Awaitable[None]]]:
        """Watch from now on. Call the result to wait until something has changed."""
        changed = asyncio.Event()

        async def until_changed() -> None:
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(LOOK_AGAIN_AFTER.total_seconds()):
                    await changed.wait()
            changed.clear()

        self.watchers[order_id].add(changed)
        try:
            yield until_changed
        finally:
            self.watchers[order_id].remove(changed)
            if not self.watchers[order_id]:
                del self.watchers[order_id]


def get_live_updates(request: Request) -> LiveUpdates:
    updates: LiveUpdates = request.app.state.live_updates
    return updates


LiveUpdatesDep = Annotated[LiveUpdates, Depends(get_live_updates)]
