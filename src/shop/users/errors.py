from collections.abc import Mapping
from http import HTTPStatus

from shop.errors import ConflictError, ForbiddenError, ShopError


class EmailTakenError(ConflictError):
    def __init__(self) -> None:
        super().__init__("There is already an account with this email address.")


class UnauthorizedError(ShopError):
    status = HTTPStatus.UNAUTHORIZED
    # HTTP requires every 401 to say how to log in.
    headers: Mapping[str, str] = {"WWW-Authenticate": "Bearer"}


class StaffOnlyError(ForbiddenError):
    def __init__(self) -> None:
        super().__init__("Only the staff of the shop may do this.")


class WrongCredentialsError(UnauthorizedError):
    def __init__(self) -> None:
        # Does not say which of the two is wrong, and so not who has an account.
        super().__init__("The email address or the password is wrong.")


class InvalidTokenError(UnauthorizedError):
    def __init__(self) -> None:
        super().__init__("The token is not valid or has expired.")


class ReusedTokenError(InvalidTokenError):
    """A refresh token was used twice, so one of the two senders is not its owner."""


class TooManyLoginsError(ShopError):
    status = HTTPStatus.TOO_MANY_REQUESTS

    def __init__(self, retry_after: int) -> None:
        super().__init__("Too many attempts to log in. Try again later.")
        # In seconds.
        self.headers = {"Retry-After": str(retry_after)}
