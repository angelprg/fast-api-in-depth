from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID, uuid7

from fastapi import APIRouter, HTTPException, Query, status

from shop.catalog.schemas import ProductCreate, ProductRead

router = APIRouter(prefix="/products", tags=["products"])

# Kept in memory for now: every restart empties it, and all apps in one process,
# including the ones built by tests, share it. Step 09 fixes the sharing.
products: dict[UUID, ProductRead] = {}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_product(data: ProductCreate) -> ProductRead:
    product = ProductRead(id=uuid7(), created_at=datetime.now(UTC), **data.model_dump())
    products[product.id] = product
    return product


@router.get("")
def list_products(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[ProductRead]:
    return list(products.values())[:limit]


@router.get("/{product_id}")
def read_product(product_id: UUID) -> ProductRead:
    if product_id not in products:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return products[product_id]
