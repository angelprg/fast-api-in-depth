from uuid import uuid7

import pytest
from mail_server import MailServer

from shop.config import Settings
from shop.notifications.email import EmailMessenger
from shop.orders.errors import MessengerError
from shop.orders.ports import MessageLine, OrderMessage

ORDER = OrderMessage(
    order_id=uuid7(),
    customer_email="ana@example.com",
    lines=[MessageLine("SHIRT-M", "Shirt, Size M", 2, 3998)],
    total_minor=3998,
)


async def test_the_store_and_the_customer_receive_an_email(
    mail_server: MailServer,
) -> None:
    settings = Settings(_env_file=None, smtp_port=mail_server.port)

    await EmailMessenger(settings).order_placed(ORDER)

    to_store, to_customer = mail_server.messages
    assert to_store["To"] == "orders@example.com"
    assert to_store["Subject"] == f"New order {ORDER.order_id}"
    assert to_customer["To"] == "ana@example.com"
    for email in mail_server.messages:
        text = str(email.get_payload())
        assert "2 x Shirt, Size M (SHIRT-M): 39.98 EUR" in text


async def test_an_unreachable_mail_server_is_reported() -> None:
    settings = Settings(_env_file=None, smtp_port=1)

    with pytest.raises(MessengerError):
        await EmailMessenger(settings).order_placed(ORDER)
