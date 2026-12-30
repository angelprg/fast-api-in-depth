"""Work that is done outside of requests, by worker processes.

Both sides use this module. The relay puts jobs into the queue, and the workers, started
with `taskiq worker shop.jobs:create_broker`, take them out and do them.
"""

import logging
from datetime import timedelta
from uuid import UUID

from httpx2 import AsyncClient
from taskiq import (
    AsyncBroker,
    ScheduleSource,
    TaskiqDepends,
    TaskiqEvents,
    TaskiqScheduler,
    TaskiqState,
)
from taskiq.schedule_sources import LabelScheduleSource
from taskiq.serializers import JSONSerializer
from taskiq_redis import ListRedisScheduleSource, RedisStreamBroker

from shop.config import Settings
from shop.database import create_engine, create_sessions
from shop.logs import configure_logging
from shop.notifications.email import EmailMessenger
from shop.notifications.webhooks import EventType, WebhookSender
from shop.orders.events import Event, OrderPlaced
from shop.orders.expiry import cancel_expired_orders
from shop.orders.handlers import announce_order
from shop.retries import RUNS_REGULARLY, Retries
from shop.telemetry import JobContext, JobMetrics, start_telemetry, trace_queries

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


async def cancel_expired_orders_job(
    state: TaskiqState = TaskiqDepends(),  # noqa: B008
) -> None:
    count = await cancel_expired_orders(state.sessions, state.settings.order_lifetime)
    if count:
        logger.info("%d orders have expired", count)


async def send_webhook_job(
    kind: EventType,
    order_id: UUID,
    state: TaskiqState = TaskiqDepends(),  # noqa: B008
) -> None:
    webhooks: WebhookSender | None = state.webhooks
    # Not every store has a system that wants to know.
    if webhooks:
        await webhooks.send(kind, order_id)


class JobQueue:
    """Fulfils the port `EventPublisher`: an event becomes one or two jobs."""

    def __init__(self, broker: AsyncBroker) -> None:
        # A fixed name, because it is stored in the queue. Jobs that are waiting there
        # must still be found after the function has been renamed.
        self.announce_order = broker.register_task(announce_order_job, "announce_order")
        self.send_webhook = broker.register_task(send_webhook_job, "send_webhook")
        # The scheduler reads this. The five stars stand for minute, hour, day, month
        # and day of the week, and mean "every minute".
        broker.register_task(
            cancel_expired_orders_job,
            "cancel_expired_orders",
            schedule=[{"cron": "* * * * *"}],
            **{RUNS_REGULARLY: True},
        )

    async def publish(self, event: Event) -> None:
        # Two jobs, because each may fail and be repeated without the other.
        if isinstance(event, OrderPlaced):
            await self.announce_order.kiq(event.order_id)
        await self.send_webhook.kiq(event.kind, event.order_id)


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
    broker = create_broker(settings)

    @broker.on_event(TaskiqEvents.CLIENT_STARTUP)
    async def start(state: TaskiqState) -> None:
        configure_logging(settings)

    # Jobs that wait for a certain time, and those that have a timetable.
    sources = [create_schedules(settings), LabelScheduleSource(broker)]
    return TaskiqScheduler(broker, sources)


def create_broker(settings: Settings | None = None) -> AsyncBroker:
    """Connect to the queue. The workers call this without settings."""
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
    broker.add_middlewares(
        JobContext(), JobMetrics(), Retries(schedules, config.job_retry_delay)
    )
    JobQueue(broker)

    # Only workers call these two.
    @broker.on_event(TaskiqEvents.WORKER_STARTUP)
    async def start(state: TaskiqState) -> None:
        # Taskiq works in a child process. On Linux, that one has no log until here.
        configure_logging(config)
        start_telemetry(config, "worker")
        state.settings = config
        state.engine = create_engine(config, "worker")
        trace_queries(state.engine)
        state.sessions = create_sessions(state.engine)
        state.messenger = EmailMessenger(config, state.sessions)
        # Keeps connections open between requests, like the pool of the database.
        state.http = AsyncClient(timeout=config.webhook_timeout.total_seconds())
        state.webhooks = None
        if config.webhook_url and config.webhook_secret:
            state.webhooks = WebhookSender(
                state.http, str(config.webhook_url), config.webhook_secret
            )

    @broker.on_event(TaskiqEvents.WORKER_SHUTDOWN)
    async def stop(state: TaskiqState) -> None:
        await state.http.aclose()
        await state.engine.dispose()

    return broker
