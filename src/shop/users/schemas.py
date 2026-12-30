from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, SecretStr

from shop.users.models import Role

# One spelling per address, so that Ana@example.com cannot register twice.
type Email = Annotated[EmailStr, AfterValidator(str.lower)]


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email
    # `SecretStr` prints as `**********`. The limit stops very long input, which would
    # keep the hash function busy.
    password: Annotated[SecretStr, Field(min_length=12, max_length=128)]


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    role: Role
    created_at: datetime


class TokenPair(BaseModel):
    """The field names come from the OAuth2 standard."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    # In seconds.
    expires_in: int
    refresh_token: str


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: Annotated[str, Field(max_length=100)]
