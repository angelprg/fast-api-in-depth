"""Work that is done outside of requests, by worker processes.

Both sides use this module. The API puts jobs into the queue, and the workers, started
with `taskiq worker shop.jobs:create_broker`, take them out and do them.
"""

import logging
from datetime import timedelta
from uuid import UUID

from taskiq import (
    AsyncBroker,
    ScheduleSource,
    TaskiqDepends,
    TaskiqEvents,
    TaskiqScheduler,
    TaskiqState,
)
from taskiq.exceptions import SendTaskError
from taskiq.serializers import JSONSerializer
from taskiq_redis import ListRedisScheduleSource, RedisStreamBroker

from shop.config import Settings
from shop.database import create_engine, create_sessions
from shop.notifications.email import EmailMessenger
from shop.orders.events import Event, OrderPlaced
from shop.orders.handlers import announce_order
from shop.retries import Retries

logger = logging.getLogger(__name__)

# After this time, another worker may take over a job that was not finished. It has to
# be longer than any job takes, or two workers would do the same one.
GIVE_UP_AFTER = timedelta(minutes=1)


# `TaskiqDepends` works like `Depends` in FastAPI. The worker fills in the state, and
# whoever creates a job only passes the order.
async def announce_order_job(
    order_id: UUID,
    state: TaskiqState = TaskiqDepends(),  # noqa: B008
) -> None:
    await announce_order(OrderPlaced(order_id), state.sessions, state.messenger)


class JobQueue:
    """Fulfils the port `EventPublisher`: each event becomes a job."""

    def __init__(self, broker: AsyncBroker) -> None:
        # A fixed name, because it is stored in the queue. Jobs that are waiting there
        # must still be found after the function has been renamed.
        self.announce_order = broker.register_task(announce_order_job, "announce_order")

    async def publish(self, event: Event) -> None:
        try:
            await self.announce_order.kiq(event.order_id)
        except SendTaskError:
            # The order is saved, so the customer must not see an error. The store does
            # not know about it yet. Step 66 closes this gap.
            logger.exception("Nobody was told about order %s", event.order_id)


class RedisSchedules(ListRedisScheduleSource):
    async def shutdown(self) -> None:
        # The library forgets to close its connections.
        await self._connection_pool.disconnect()


def create_schedules(settings: Settings) -> ScheduleSource:
    """Jobs that have to wait for a certain time, before they go into the queue."""
    # The default is `pickle`, a format that can contain code. Whoever is able to write
    # to Redis could then run anything in our processes.
    return RedisSchedules(str(settings.redis_url), serializer=JSONSerializer())


def create_scheduler() -> TaskiqScheduler:
    """For `taskiq scheduler shop.jobs:create_scheduler`. Only one may run at a time."""
    settings = Settings()
    return TaskiqScheduler(create_broker(settings), [create_schedules(settings)])


def create_broker(settings: Settings | None = None) -> AsyncBroker:
    """Connect to the queue. The API passes its settings, the workers pass none."""
    config = settings or Settings()
    broker = RedisStreamBroker(
        str(config.redis_url),
        queue_name="jobs",
        # Also deliver jobs that are older than the first worker. The default would
        # silently skip them.
        consumer_id="0",
        # Redis keeps finished jobs until there are about this many.
        maxlen=100_000,
        idle_timeout=int(GIVE_UP_AFTER.total_seconds() * 1000),
        # If a worker dies while it looks for unfinished jobs, others may look again.
        unacknowledged_lock_timeout=10,
    )
    schedules = create_schedules(config)
    broker.add_middlewares(Retries(schedules, config.job_retry_delay))
    JobQueue(broker)

    # Only workers call these two. The API has its own engine.
    @broker.on_event(TaskiqEvents.WORKER_STARTUP)
    async def start(state: TaskiqState) -> None:
        # Taskiq works in a child process. On Linux, that one has no log until here.
        logging.basicConfig(level=logging.INFO)
        state.engine = create_engine(config)
        state.sessions = create_sessions(state.engine)
        state.messenger = EmailMessenger(config, state.sessions)

    @broker.on_event(TaskiqEvents.WORKER_SHUTDOWN)
    async def stop(state: TaskiqState) -> None:
        await state.engine.dispose()

    return broker
