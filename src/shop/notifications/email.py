"""An adapter for the port `OrderMessenger`: it sends the news as emails."""

import asyncio
from email.message import EmailMessage
from uuid import UUID

import aiosmtplib
from sqlalchemy.dialects.postgresql import insert

from shop.config import Settings
from shop.database import SessionFactory
from shop.notifications.models import Recipient, SentEmail
from shop.orders.errors import MessengerError
from shop.orders.ports import OrderMessage


def order_text(order: OrderMessage) -> str:
    lines = [
        f"{line.quantity} x {line.name} ({line.sku}): {line.total}"
        for line in order.lines
    ]
    return "\n".join([*lines, "", f"Total: {order.total}"])


class EmailMessenger:
    def __init__(self, settings: Settings, sessions: SessionFactory) -> None:
        self.settings = settings
        self.sessions = sessions

    async def order_placed(self, message: OrderMessage) -> None:
        text = order_text(message)
        to_store = self.send_once(
            message.order_id,
            Recipient.STORE,
            self.settings.store_email,
            f"New order {message.order_id}",
            f"{message.customer_email} has ordered:\n\n{text}\n",
        )
        to_customer = self.send_once(
            message.order_id,
            Recipient.CUSTOMER,
            message.customer_email,
            "We have received your order",
            f"Thank you for your order {message.order_id}.\n\n{text}\n",
        )
        try:
            async with asyncio.timeout(self.settings.mail_timeout.total_seconds()):
                # Not a `TaskGroup`: it would cancel one email because the other failed.
                results = await asyncio.gather(
                    to_store, to_customer, return_exceptions=True
                )
        except TimeoutError as error:
            raise MessengerError from error
        for result in results:
            if isinstance(result, BaseException):
                raise result

    async def send_once(
        self,
        order_id: UUID,
        recipient: Recipient,
        address: str,
        subject: str,
        text: str,
    ) -> None:
        """Do nothing if this email was already sent. Jobs can run more than once."""
        async with self.sessions() as session, session.begin():
            # If another worker is sending the same email right now, this waits for it.
            is_new = await session.scalar(
                insert(SentEmail)
                .values(order_id=order_id, recipient=recipient)
                .on_conflict_do_nothing()
                .returning(SentEmail.order_id)
            )
            if is_new:
                # An error in here takes the row back, and the next attempt sends it.
                await self.send(address, subject, text)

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
