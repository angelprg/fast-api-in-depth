import asyncio
from dataclasses import replace
from datetime import timedelta
from time import perf_counter

import pytest
from conftest import ORDER_MESSAGE
from mail_server import MailServer

from shop.config import Settings
from shop.database import SessionFactory
from shop.notifications.email import EmailMessenger
from shop.orders.errors import MessengerError


async def test_the_store_and_the_customer_receive_an_email(
    mail_server: MailServer, email_sessions: SessionFactory
) -> None:
    settings = Settings(_env_file=None, smtp_port=mail_server.port)

    await EmailMessenger(settings, email_sessions).order_placed(ORDER_MESSAGE)

    # They are sent at the same time, so either can arrive first.
    to_customer, to_store = sorted(mail_server.messages, key=lambda mail: mail["To"])
    assert to_store["To"] == "orders@example.com"
    assert to_store["Subject"] == f"New order {ORDER_MESSAGE.order_id}"
    assert to_customer["To"] == "ana@example.com"
    for email in mail_server.messages:
        text = str(email.get_payload())
        assert "2 x Shirt, Size M (SHIRT-M): 39.98 EUR" in text


async def test_an_unreachable_mail_server_is_reported(
    email_sessions: SessionFactory,
) -> None:
    settings = Settings(_env_file=None, smtp_port=1)

    with pytest.raises(MessengerError):
        await EmailMessenger(settings, email_sessions).order_placed(ORDER_MESSAGE)


async def test_both_emails_are_sent_at_the_same_time(
    email_sessions: SessionFactory,
) -> None:
    with MailServer(delay=0.2) as slow:
        settings = Settings(_env_file=None, smtp_port=slow.port)
        start = perf_counter()
        await EmailMessenger(settings, email_sessions).order_placed(ORDER_MESSAGE)
        seconds = perf_counter() - start

    assert len(slow.messages) == 2
    assert seconds < 0.35


async def test_nobody_waits_forever_for_a_mail_server(
    email_sessions: SessionFactory,
) -> None:
    with MailServer(delay=5) as very_slow:
        settings = Settings(
            _env_file=None,
            smtp_port=very_slow.port,
            mail_timeout=timedelta(seconds=0.1),
        )
        start = perf_counter()
        with pytest.raises(MessengerError):
            await EmailMessenger(settings, email_sessions).order_placed(ORDER_MESSAGE)

    assert perf_counter() - start < 1


async def test_an_email_is_sent_only_once(
    mail_server: MailServer, email_sessions: SessionFactory
) -> None:
    settings = Settings(_env_file=None, smtp_port=mail_server.port)
    messenger = EmailMessenger(settings, email_sessions)

    await messenger.order_placed(ORDER_MESSAGE)
    await messenger.order_placed(ORDER_MESSAGE)

    assert len(mail_server.messages) == 2


async def test_two_workers_with_the_same_job_send_one_email(
    email_sessions: SessionFactory,
) -> None:
    with MailServer(delay=0.2) as slow:
        settings = Settings(_env_file=None, smtp_port=slow.port)
        messenger = EmailMessenger(settings, email_sessions)
        await asyncio.gather(
            messenger.order_placed(ORDER_MESSAGE), messenger.order_placed(ORDER_MESSAGE)
        )

    assert len(slow.messages) == 2


async def test_only_the_missing_email_is_repeated(
    mail_server: MailServer, email_sessions: SessionFactory
) -> None:
    settings = Settings(_env_file=None, smtp_port=mail_server.port)
    messenger = EmailMessenger(settings, email_sessions)
    # A line break in an address is not allowed. Only the email to the customer fails.
    broken = replace(ORDER_MESSAGE, customer_email="ana\n@example.com")

    with pytest.raises(ValueError, match="linefeed"):
        await messenger.order_placed(broken)
    await messenger.order_placed(ORDER_MESSAGE)

    recipients = sorted(mail["To"] for mail in mail_server.messages)
    assert recipients == ["ana@example.com", "orders@example.com"]
