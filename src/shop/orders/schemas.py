from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AliasPath, BaseModel, ConfigDict, Field

from shop.orders.models import OrderStatus

# The API stays as it was, with plain numbers. The path says where to find them:
# `order.total.minor` becomes `total_minor`.
Total = Annotated[int, Field(validation_alias=AliasPath("total", "minor"))]


class OrderLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    variant_id: UUID
    sku: str
    name: str
    unit_price_minor: Annotated[
        int, Field(validation_alias=AliasPath("unit_price", "minor"))
    ]
    quantity: Annotated[int, Field(validation_alias=AliasPath("quantity", "pieces"))]
    total_minor: Total


class OrderStatusRead(BaseModel):
    status: OrderStatus


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: OrderStatus
    created_at: datetime
    lines: list[OrderLineRead]
    total_minor: Total
    currency: Literal["EUR"] = "EUR"
