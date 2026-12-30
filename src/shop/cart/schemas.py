from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from shop.cart.models import MAX_QUANTITY

type Quantity = Annotated[int, Field(strict=True, ge=1, le=MAX_QUANTITY)]


class CartItemAdd(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variant_id: UUID
    quantity: Quantity = 1


class CartItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: Quantity


class CartLine(BaseModel):
    variant_id: UUID
    sku: str
    name: str
    unit_price_minor: int
    quantity: int
    total_minor: int
    # May be lower than `quantity`. A cart does not reserve anything.
    available: int


class CartRead(BaseModel):
    lines: list[CartLine]
    total_minor: int
    currency: Literal["EUR"] = "EUR"
