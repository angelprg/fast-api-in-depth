"""Limits how often somebody can try to log in, to stop the guessing of passwords."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from shop.users.errors import TooManyLoginsError

MAX_ATTEMPTS = 5
WINDOW_SECONDS = 15 * 60


@dataclass
class LoginLimiter:
    """Counts attempts in the memory of this process."""

    # Tests replace the clock, so that they do not have to wait.
    clock: Callable[[], float] = time.monotonic
    # For each key, the number of attempts and the time at which counting starts again.
    attempts: dict[str, tuple[int, float]] = field(default_factory=dict)

    async def count_attempt(self, key: str) -> None:
        """Count before checking the password, so parallel attempts count as well."""
        now = self.clock()
        count, resets_at = self.attempts.get(key, (0, now + WINDOW_SECONDS))
        if now >= resets_at:
            count, resets_at = 0, now + WINDOW_SECONDS
        self.attempts[key] = (count + 1, resets_at)
        if count + 1 > MAX_ATTEMPTS:
            raise TooManyLoginsError(retry_after=int(resets_at - now) + 1)

    async def reset(self, key: str) -> None:
        """Forget the attempts after a successful login."""
        self.attempts.pop(key, None)
