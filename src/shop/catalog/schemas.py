"""The shapes of catalog data that enter and leave the API."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

# `type` creates a named type alias (Python 3.12). `Annotated` keeps `str` as the type
# and attaches rules to it, which mypy ignores and Pydantic enforces.
type Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]

# The part of a URL that identifies something to people, such as `red-cotton-shirt`.
type Slug = Annotated[
    str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=200)
]


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    slug: Slug


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str


class ProductCreate(BaseModel):
    """What a client sends to create a product."""

    # The default is to drop unknown fields silently, which hides a client's typos.
    model_config = ConfigDict(extra="forbid")

    name: Name
    slug: Slug
    description: Annotated[str, Field(max_length=5000)] = ""
    category_id: UUID | None = None


class ProductUpdate(BaseModel):
    """What a client sends to change a product. Fields left out stay as they are."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    slug: Slug | None = None
    description: Annotated[str, Field(max_length=5000)] | None = None
    # The only field that accepts `null`, which removes the product from its category.
    category_id: UUID | None = None

    # Validators do not run for defaults, so this only sees a `null` that was sent.
    @field_validator("name", "slug", "description", mode="before")
    @classmethod
    def reject_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Leave the field out instead of sending null")
        return value


class ProductRead(BaseModel):
    """What the API returns. Only the fields listed here can ever leave it."""

    # Lets Pydantic read attributes from an ordinary object, not only from a dict.
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    description: str
    category: CategoryRead | None
    created_at: datetime
