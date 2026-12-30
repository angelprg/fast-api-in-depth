from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from shop.users.errors import (
    EmailTakenError,
    InvalidTokenError,
    WrongCredentialsError,
)
from shop.users.models import User
from shop.users.passwords import DUMMY_HASH, hash_password, verify_password
from shop.users.schemas import UserCreate


async def register(session: AsyncSession, data: UserCreate) -> User:
    password_hash = await hash_password(data.password.get_secret_value())
    user = User(email=data.email, password_hash=password_hash)
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as error:
        if '"uq_users_email"' in str(error.orig):
            raise EmailTakenError from error
        raise
    return user


async def log_in(session: AsyncSession, email: str, password: str) -> User:
    user = await session.scalar(select(User).where(User.email == email.lower()))
    # Always check a hash. An immediate answer for unknown addresses would reveal who
    # has an account.
    password_hash = user.password_hash if user else DUMMY_HASH
    password_matches = await verify_password(password, password_hash)
    if user is None or not password_matches:
        raise WrongCredentialsError
    return user


async def get_token_owner(session: AsyncSession, user_id: UUID) -> User:
    user = await session.get(User, user_id)
    if user is None:
        # The token is genuine, but the account has been deleted since.
        raise InvalidTokenError
    return user
