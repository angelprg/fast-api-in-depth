from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from shop.config import SettingsDep
from shop.database import SessionDep
from shop.users import service
from shop.users.dependencies import CurrentUser
from shop.users.schemas import AccessToken, UserCreate, UserRead
from shop.users.tokens import create_access_token

router = APIRouter(prefix="/users", tags=["users"])
auth_router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, session: SessionDep) -> UserRead:
    user = await service.register(session, data)
    await session.commit()
    return UserRead.model_validate(user)


@router.get("/me")
async def read_current_user(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)


# OAuth2 prescribes a form with the fields `username` and `password`, not JSON. The
# user name of this shop is the email address.
@auth_router.post("/token")
async def log_in(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
    settings: SettingsDep,
) -> AccessToken:
    user = await service.log_in(session, form.username, form.password)
    token = create_access_token(
        user.id, settings.jwt_secret, settings.access_token_lifetime
    )
    return AccessToken(
        access_token=token,
        expires_in=int(settings.access_token_lifetime.total_seconds()),
    )
