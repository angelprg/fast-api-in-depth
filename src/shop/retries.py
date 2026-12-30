"""What happens to jobs that fail: they are repeated later, or put aside in the end."""

import logging
import random
from datetime import UTC, datetime, timedelta
from typing import Any

from taskiq import (
    AsyncBroker,
    ScheduleSource,
    TaskiqMessage,
    TaskiqMiddleware,
    TaskiqResult,
)
from taskiq.kicker import AsyncKicker

from shop.logs import current_context, set_context

logger = logging.getLogger(__name__)

FAILED_JOBS = "failed-jobs"
MAX_ATTEMPTS = 10
# A label for jobs that have a timetable.
RUNS_REGULARLY = "runs_regularly"


def waiting_time(attempt: int, first_delay: timedelta) -> timedelta:
    """Twice as long after each attempt, but for each job a little different."""
    delay: timedelta = first_delay * 2 ** (attempt - 1)
    # Many jobs fail at the same moment, when a mail server goes down. Without chance,
    # they would all come back at the same moment too.
    return delay * random.uniform(0.5, 1)


class Retries(TaskiqMiddleware):
    """Taskiq calls middlewares around each job, like FastAPI does around requests."""

    def __init__(self, schedules: ScheduleSource, first_delay: timedelta) -> None:
        super().__init__()
        self.schedules = schedules
        self.first_delay = first_delay

    async def shutdown(self) -> None:
        await self.schedules.shutdown()

    async def on_error(
        self,
        message: TaskiqMessage,
        result: TaskiqResult[Any],
        exception: BaseException,
    ) -> None:
        # The next run is coming anyway.
        if RUNS_REGULARLY in message.labels:
            return
        # Labels travel with the job, like the headers of a request.
        attempt = int(message.labels.get("attempt", 1))
        job = again(self.broker, message)
        # The original counts as done only after this method, so a crash in here leads
        # to one more attempt and not to a lost job.
        if attempt < MAX_ATTEMPTS:
            time = datetime.now(UTC) + waiting_time(attempt, self.first_delay)
            await job.with_labels(attempt=attempt + 1).schedule_by_time(
                self.schedules, time, *message.args, **message.kwargs
            )
        else:
            logger.error(
                "Gave up on job %s after %d attempts", message.task_id, attempt
            )
            await job.with_labels(
                queue_name=FAILED_JOBS, error=f"{type(exception).__name__}: {exception}"
            ).kiq(*message.args, **message.kwargs)


class JobContext(TaskiqMiddleware):
    """Lets a job know which request it comes from, so that its log does, too."""

    def pre_send(self, message: TaskiqMessage) -> TaskiqMessage:
        # A repeated job comes from the scheduler. It knows nothing about the request,
        # but the job still has its label.
        message.labels = {**current_context(), **message.labels}
        return message

    def pre_execute(self, message: TaskiqMessage) -> TaskiqMessage:
        # Each job runs in a task of its own, as each request does.
        context = {"job": message.task_name, "job_id": message.task_id}
        if request_id := message.labels.get("request_id"):
            context["request_id"] = request_id
        set_context(context)
        return message


def again(broker: AsyncBroker, message: TaskiqMessage) -> AsyncKicker[Any, Any]:
    """The same job, ready to be put into a queue once more."""
    kept = {"attempt", "request_id"}
    labels = {name: message.labels[name] for name in kept & message.labels.keys()}
    kicker: AsyncKicker[Any, Any] = AsyncKicker(message.task_name, broker, labels)
    return kicker.with_task_id(message.task_id)
