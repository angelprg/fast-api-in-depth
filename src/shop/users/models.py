from datetime import datetime
from uuid import UUID, uuid7

from sqlalchemy import ForeignKey, func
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


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[UUID] = mapped_column(
        primary_key=True, init=False, default_factory=uuid7
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # The same for all tokens that descend from one login.
    family_id: Mapped[UUID] = mapped_column(index=True)
    # Only a hash, as with passwords. A stolen database contains no usable tokens.
    token_hash: Mapped[str] = mapped_column(unique=True, repr=False)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None] = mapped_column(default=None)
