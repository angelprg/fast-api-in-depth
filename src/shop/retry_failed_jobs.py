"""Gives all failed jobs another chance, after the reason for the failures is gone.

Run it with `python -m shop.retry_failed_jobs`.
"""

import asyncio
from typing import cast

from redis.asyncio import Redis

from shop.config import Settings
from shop.jobs import create_broker
from shop.retries import FAILED_JOBS, again


async def retry_failed_jobs(settings: Settings) -> int:
    broker = create_broker(settings)
    await broker.startup()
    count = 0
    async with Redis.from_url(str(settings.redis_url)) as redis:
        # Redis could return many shapes, and mypy cannot know which one this is.
        failed = cast(
            "list[tuple[bytes, dict[bytes, bytes]]]", await redis.xrange(FAILED_JOBS)
        )
        for entry_id, fields in failed:
            message = broker.formatter.loads(fields[b"data"])
            job = again(broker, message).with_labels(attempt=1)
            await job.kiq(*message.args, **message.kwargs)
            # Only now, because a job that exists twice is better than none.
            await redis.xdel(FAILED_JOBS, entry_id)
            count += 1
    await broker.shutdown()
    return count


if __name__ == "__main__":
    print(f"{asyncio.run(retry_failed_jobs(Settings()))} jobs are in the queue again.")
