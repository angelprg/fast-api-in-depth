"""Limits how often somebody can try to log in, to stop the guessing of passwords."""

import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from shop.users.errors import TooManyLoginsError

MAX_ATTEMPTS = 5
WINDOW_SECONDS = 15 * 60

logger = logging.getLogger(__name__)


class LoginLimiter:
    """Counts attempts in Redis, where all processes see the same numbers."""

    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    async def count_attempt(self, key: str) -> None:
        """Count before checking the password, so parallel attempts count as well."""
        name = f"login-attempts:{key}"
        try:
            # Redis runs the three commands together, with nothing in between.
            async with self.redis.pipeline(transaction=True) as pipe:
                # Only the first attempt creates the counter. Redis deletes it later.
                pipe.set(name, 0, ex=WINDOW_SECONDS, nx=True)
                pipe.incr(name)
                pipe.ttl(name)
                _, count, seconds_left = await pipe.execute()
        except RedisError:
            # Without Redis there is no limit, but people can still log in.
            logger.exception("Cannot count login attempts")
            return
        if count > MAX_ATTEMPTS:
            raise TooManyLoginsError(retry_after=seconds_left)

    async def reset(self, key: str) -> None:
        """Forget the attempts after a successful login."""
        try:
            await self.redis.delete(f"login-attempts:{key}")
        except RedisError:
            logger.exception("Cannot reset login attempts")
