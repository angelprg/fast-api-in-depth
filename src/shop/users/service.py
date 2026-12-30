from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from shop.users.errors import EmailTakenError
from shop.users.models import User
from shop.users.passwords import hash_password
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
