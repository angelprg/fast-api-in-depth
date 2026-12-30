"""Keeps people logged in with refresh tokens, which are replaced on every use.

All tokens that descend from one login form a family. A thief and the owner cannot both
use the newest one, so sooner or later somebody presents a token that was already
used. Then the whole family is deleted, and both have to log in again.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid7

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from shop.users.errors import InvalidTokenError, ReusedTokenError
from shop.users.models import RefreshToken


def hash_token(token: str) -> str:
    # A fast hash is enough here. Unlike a password, 256 random bits cannot be guessed.
    return hashlib.sha256(token.encode()).hexdigest()


def add_token(
    session: AsyncSession, user_id: UUID, family_id: UUID, expires_at: datetime
) -> str:
    token = secrets.token_urlsafe(32)
    session.add(
        RefreshToken(
            user_id=user_id,
            family_id=family_id,
            token_hash=hash_token(token),
            expires_at=expires_at,
        )
    )
    return token


def start_session(session: AsyncSession, user_id: UUID, lifetime: timedelta) -> str:
    """Create the first refresh token after a login."""
    return add_token(session, user_id, uuid7(), datetime.now(UTC) + lifetime)


async def continue_session(session: AsyncSession, token: str) -> tuple[UUID, str]:
    """Exchange a refresh token. Return the id of the user and the next token."""
    # FOR UPDATE locks the row until the commit. If the same token arrives twice at the
    # same moment, the second request waits, and then sees that it was used.
    stored = await session.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(token))
        .with_for_update()
    )
    if stored is None:
        raise InvalidTokenError
    if stored.used_at is not None:
        await delete_family(session, stored.family_id)
        raise ReusedTokenError
    if stored.expires_at <= datetime.now(UTC):
        raise InvalidTokenError

    stored.used_at = datetime.now(UTC)
    # The end stays the same, so a login never lasts longer than its lifetime.
    new_token = add_token(session, stored.user_id, stored.family_id, stored.expires_at)
    return stored.user_id, new_token


async def end_session(session: AsyncSession, token: str) -> None:
    """Log out. An unknown token is not an error: the result is the same."""
    family_id = await session.scalar(
        select(RefreshToken.family_id).where(
            RefreshToken.token_hash == hash_token(token)
        )
    )
    if family_id is not None:
        await delete_family(session, family_id)


async def delete_family(session: AsyncSession, family_id: UUID) -> None:
    await session.execute(
        delete(RefreshToken).where(RefreshToken.family_id == family_id)
    )
