"""Checks that nothing blocks the event loop, which would stop all other requests."""

import asyncio
from contextlib import suppress
from time import perf_counter

import pytest
from conftest import ORDER_MESSAGE
from mail_server import MailServer

from shop.config import Settings
from shop.notifications.email import EmailMessenger


class Watcher:
    """Wakes up every few milliseconds, and notes the longest time it had to wait."""

    longest_pause = 0.0

    async def watch(self) -> None:
        while True:
            before = perf_counter()
            await asyncio.sleep(0.005)
            self.longest_pause = max(self.longest_pause, perf_counter() - before)


@pytest.mark.xfail(strict=True, reason="smtplib blocks. Step 43 fixes this.")
async def test_a_slow_mail_server_does_not_stop_other_requests() -> None:
    watcher = Watcher()
    with MailServer(delay=0.3) as slow:
        messenger = EmailMessenger(Settings(_env_file=None, smtp_port=slow.port))
        watching = asyncio.create_task(watcher.watch())
        # Gives the watcher a chance to start.
        await asyncio.sleep(0)
        await messenger.order_placed(ORDER_MESSAGE)
        # And here, a chance to notice how late it is.
        await asyncio.sleep(0.01)
    watching.cancel()
    with suppress(asyncio.CancelledError):
        await watching

    assert watcher.longest_pause < 0.2
