"""An adapter for the port `OrderMessenger`: it sends the news as emails."""

import asyncio
from email.message import EmailMessage

import aiosmtplib

from shop.config import Settings
from shop.orders.errors import MessengerError
from shop.orders.ports import OrderMessage


def money(minor: int) -> str:
    return f"{minor // 100}.{minor % 100:02} EUR"


def order_text(order: OrderMessage) -> str:
    lines = [
        f"{line.quantity} x {line.name} ({line.sku}): {money(line.total_minor)}"
        for line in order.lines
    ]
    return "\n".join([*lines, "", f"Total: {money(order.total_minor)}"])


class EmailMessenger:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def order_placed(self, message: OrderMessage) -> None:
        text = order_text(message)
        to_store = self.send(
            self.settings.store_email,
            f"New order {message.order_id}",
            f"{message.customer_email} has ordered:\n\n{text}\n",
        )
        to_customer = self.send(
            message.customer_email,
            "We have received your order",
            f"Thank you for your order {message.order_id}.\n\n{text}\n",
        )
        limit = self.settings.mail_timeout.total_seconds()
        failed = False
        try:
            # The outer block limits the time. The inner one ends when both tasks have,
            # and if one of them fails, it cancels the other.
            async with asyncio.timeout(limit), asyncio.TaskGroup() as tasks:
                tasks.create_task(to_store)
                tasks.create_task(to_customer)
        # Both may fail, so the errors arrive in a group, and `except*` (Python 3.11)
        # looks inside it.
        except* MessengerError, TimeoutError:
            failed = True
        # The callers expect one ordinary error. Raised in the `except*` block above, it
        # would be wrapped in a group again.
        if failed:
            raise MessengerError

    async def send(self, recipient: str, subject: str, text: str) -> None:
        email = EmailMessage()
        email["From"] = self.settings.mail_from
        email["To"] = recipient
        email["Subject"] = subject
        email.set_content(text)
        try:
            await aiosmtplib.send(
                email,
                hostname=self.settings.smtp_host,
                port=self.settings.smtp_port,
            )
        except (OSError, aiosmtplib.SMTPException) as error:
            raise MessengerError from error
