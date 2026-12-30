from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import Enum, func
from sqlalchemy.orm import Mapped, mapped_column

from shop.database import Base


class Recipient(StrEnum):
    STORE = "store"
    CUSTOMER = "customer"


class SentEmail(Base):
    """What was already sent. The primary key makes a second row impossible.

    It contains no address, because there is no need to store it in one more place.
    """

    __tablename__ = "sent_emails"

    order_id: Mapped[UUID] = mapped_column(primary_key=True)
    recipient: Mapped[Recipient] = mapped_column(
        Enum(
            Recipient,
            native_enum=False,
            values_callable=lambda recipients: [each.value for each in recipients],
        ),
        primary_key=True,
    )
    sent_at: Mapped[datetime] = mapped_column(init=False, server_default=func.now())
