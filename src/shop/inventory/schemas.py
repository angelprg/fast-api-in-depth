from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StockUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    on_hand: Annotated[int, Field(strict=True, ge=0, le=1_000_000)]


class StockRead(BaseModel):
    """The numbers for the staff."""

    model_config = ConfigDict(from_attributes=True)

    variant_id: UUID
    on_hand: int
    reserved: int
    available: int


class AvailabilityQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Repeated in the URL: `?variant_id=...&variant_id=...`.
    variant_id: Annotated[list[UUID], Field(min_length=1, max_length=100)]


class Availability(BaseModel):
    """The only number that customers need."""

    variant_id: UUID
    available: int
