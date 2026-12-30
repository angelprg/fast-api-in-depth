"""Sends many emails at the same time in three ways, and measures how long it takes.

Run it with `uv run python examples/email_clients.py`. It brings its own mail server.
"""

import asyncio
import smtplib
from collections.abc import Awaitable, Callable
from email.message import EmailMessage
from time import perf_counter

import aiosmtplib
from mail_server import MailServer

EMAILS = 100


def new_email() -> EmailMessage:
    email = EmailMessage()
    email["From"] = "shop@example.com"
    email["To"] = "ana@example.com"
    email.set_content("Hello")
    return email


def send_blocking(port: int) -> None:
    with smtplib.SMTP("127.0.0.1", port) as smtp:
        smtp.send_message(new_email())


async def in_the_event_loop(port: int) -> None:
    send_blocking(port)


async def in_a_thread(port: int) -> None:
    # Hands the function to a pool of threads, and waits without blocking.
    await asyncio.to_thread(send_blocking, port)


async def with_an_async_client(port: int) -> None:
    await aiosmtplib.send(new_email(), hostname="127.0.0.1", port=port)


async def measure(
    send: Callable[[int], Awaitable[None]], emails: int = EMAILS, delay: float = 0.1
) -> float:
    with MailServer(delay) as server:
        start = perf_counter()
        await asyncio.gather(*(send(server.port) for _ in range(emails)))
        seconds = perf_counter() - start
        assert len(server.messages) == emails
    return seconds


async def main() -> None:
    print(f"{EMAILS} emails at once, and the server needs 0.1 s for each:")
    for send in [in_the_event_loop, in_a_thread, with_an_async_client]:
        print(f"  {send.__name__:<22}{await measure(send):6.2f} s")


if __name__ == "__main__":
    asyncio.run(main())
