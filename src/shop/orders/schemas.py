from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from shop.orders.models import OrderStatus


class OrderLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    variant_id: UUID
    sku: str
    name: str
    unit_price_minor: int
    quantity: int
    total_minor: int


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: OrderStatus
    created_at: datetime
    lines: list[OrderLineRead]
    total_minor: int
    currency: Literal["EUR"] = "EUR"
