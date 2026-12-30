from datetime import datetime
from uuid import UUID, uuid7

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column

from shop.database import Base


class Product(Base):
    __tablename__ = "products"

    # `init=False` keeps a column out of the constructor. The key is created in Python,
    # so it is known before the row is saved.
    id: Mapped[UUID] = mapped_column(
        primary_key=True, init=False, default_factory=uuid7
    )
    name: Mapped[str]
    slug: Mapped[str] = mapped_column(unique=True)
    description: Mapped[str] = mapped_column(default="")
    # PostgreSQL fills this in, so every process uses the same clock.
    created_at: Mapped[datetime] = mapped_column(init=False, server_default=func.now())
