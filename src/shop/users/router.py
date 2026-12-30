from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from shop.config import Settings, SettingsDep
from shop.database import SessionDep
from shop.users import service, sessions
from shop.users.dependencies import CurrentUser
from shop.users.errors import ReusedTokenError
from shop.users.schemas import RefreshRequest, TokenPair, UserCreate, UserRead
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


def token_pair(user_id: UUID, refresh_token: str, settings: Settings) -> TokenPair:
    lifetime = settings.access_token_lifetime
    return TokenPair(
        access_token=create_access_token(user_id, settings.jwt_secret, lifetime),
        expires_in=int(lifetime.total_seconds()),
        refresh_token=refresh_token,
    )


# OAuth2 prescribes a form with the fields `username` and `password`, not JSON. The
# user name of this shop is the email address.
@auth_router.post("/token")
async def log_in(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
    settings: SettingsDep,
) -> TokenPair:
    user = await service.log_in(session, form.username, form.password)
    refresh_token = sessions.start_session(
        session, user.id, settings.refresh_token_lifetime
    )
    await session.commit()
    return token_pair(user.id, refresh_token, settings)


@auth_router.post("/refresh")
async def refresh(
    data: RefreshRequest, session: SessionDep, settings: SettingsDep
) -> TokenPair:
    try:
        user_id, new_token = await sessions.continue_session(
            session, data.refresh_token
        )
    except ReusedTokenError:
        # The family was deleted. Without this commit, the error would undo that.
        await session.commit()
        raise
    await session.commit()
    return token_pair(user_id, new_token, settings)


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def log_out(data: RefreshRequest, session: SessionDep) -> None:
    await sessions.end_session(session, data.refresh_token)
    await session.commit()
