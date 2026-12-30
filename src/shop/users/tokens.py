"""Creates and checks access tokens. A token says who somebody is, and until when."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pydantic import SecretStr

from shop.users.errors import InvalidTokenError

ALGORITHM = "HS256"


def create_access_token(user_id: UUID, secret: SecretStr, lifetime: timedelta) -> str:
    now = datetime.now(UTC)
    # Anybody can read this. The signature only proves that nobody changed it.
    claims = {"sub": str(user_id), "iat": now, "exp": now + lifetime}
    return jwt.encode(claims, secret.get_secret_value(), algorithm=ALGORITHM)


def read_access_token(token: str, secret: SecretStr) -> UUID:
    """Return the id of the user, if the token is genuine and has not expired."""
    try:
        claims = jwt.decode(
            token,
            secret.get_secret_value(),
            # Never take the algorithm from the token: the sender controls it.
            algorithms=[ALGORITHM],
            options={"require": ["sub", "exp"]},
        )
        return UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError) as error:
        raise InvalidTokenError from error
