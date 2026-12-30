from datetime import datetime
from uuid import UUID, uuid7

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column

from shop.database import Base


class User(Base):
    # `user` is a reserved word in PostgreSQL, one more reason for the plural.
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(
        primary_key=True, init=False, default_factory=uuid7
    )
    email: Mapped[str] = mapped_column(unique=True)
    # `repr=False` keeps the hash out of logs and error messages.
    password_hash: Mapped[str] = mapped_column(repr=False)
    created_at: Mapped[datetime] = mapped_column(init=False, server_default=func.now())
