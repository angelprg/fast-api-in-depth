"""An adapter for the port `OrderMessenger`: it sends the news as emails."""

import smtplib
from email.message import EmailMessage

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
        self.send(
            self.settings.store_email,
            f"New order {message.order_id}",
            f"{message.customer_email} has ordered:\n\n{text}\n",
        )
        self.send(
            message.customer_email,
            "We have received your order",
            f"Thank you for your order {message.order_id}.\n\n{text}\n",
        )

    def send(self, recipient: str, subject: str, text: str) -> None:
        email = EmailMessage()
        email["From"] = self.settings.mail_from
        email["To"] = recipient
        email["Subject"] = subject
        email.set_content(text)
        try:
            with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port) as smtp:
                smtp.send_message(email)
        except OSError as error:
            # Every error of smtplib is an OSError, just like a refused connection.
            raise MessengerError from error
