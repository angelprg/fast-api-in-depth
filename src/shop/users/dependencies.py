"""What other modules may use to find out who is calling."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer

from shop.config import SettingsDep
from shop.database import SessionDep
from shop.users import service
from shop.users.models import User
from shop.users.tokens import read_access_token

# Takes the token from the `Authorization: Bearer ...` header, or answers 401. The
# address is only for the login button in /docs.
bearer_token = OAuth2PasswordBearer(tokenUrl="auth/token")


async def get_current_user(
    token: Annotated[str, Depends(bearer_token)],
    settings: SettingsDep,
    session: SessionDep,
) -> User:
    user_id = read_access_token(token, settings.jwt_secret)
    return await service.get_token_owner(session, user_id)


CurrentUser = Annotated[User, Depends(get_current_user)]
