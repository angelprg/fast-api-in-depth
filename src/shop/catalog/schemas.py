"""The shapes of catalog data that enter and leave the API."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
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


# Stock keeping unit: the code that a shop uses for one exact item.
type Sku = Annotated[
    str, StringConstraints(pattern=r"^[A-Z0-9]+(-[A-Z0-9]+)*$", max_length=50)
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


class VariantCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: Sku
    name: Name
    # `strict` refuses "1999" and 19.0, which Pydantic would otherwise convert.
    price_minor: Annotated[int, Field(strict=True, ge=0, le=100_000_000)]


class VariantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sku: str
    name: str
    price_minor: int
    # The store has one currency. Clients still should not have to guess it.
    currency: Literal["EUR"] = "EUR"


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
    variants: list[VariantRead]
    created_at: datetime


class ListedProduct(ProductRead):
    """A product in a list, with everything that a card on a website shows."""

    image_url: str | None


class ProductSort(StrEnum):
    """The members are strings, so they can be compared with and sent as text."""

    NEWEST = "newest"
    OLDEST = "oldest"
    NAME = "name"


class ProductQuery(BaseModel):
    """The query parameters of the product listing."""

    # A misspelled filter would otherwise be ignored, and return far too much.
    model_config = ConfigDict(extra="forbid")

    category: Slug | None = None
    min_price: Annotated[int, Field(ge=0)] | None = None
    max_price: Annotated[int, Field(ge=0)] | None = None
    sort: ProductSort = ProductSort.NEWEST
    limit: Annotated[int, Field(ge=1, le=100)] = 20
    cursor: str | None = None

    # Runs after all fields were checked, so it can compare them with each other.
    @model_validator(mode="after")
    def prices_are_in_order(self) -> Self:
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price must not be greater than max_price")
        return self


class SearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    q: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)
    ]
    limit: Annotated[int, Field(ge=1, le=100)] = 20


class SearchResults(BaseModel):
    items: list[ListedProduct]


class ProductPosition(BaseModel):
    """Where a page ended: the values of its last product that the sorting uses."""

    sort: ProductSort
    name: str
    id: UUID
