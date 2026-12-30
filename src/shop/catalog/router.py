from datetime import UTC, datetime
from typing import Annotated
from uuid import uuid7

from fastapi import APIRouter, Query, status

from shop.catalog.dependencies import ExistingProduct, ProductStoreDep
from shop.catalog.schemas import ProductCreate, ProductRead

router = APIRouter(prefix="/products", tags=["products"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_product(data: ProductCreate, store: ProductStoreDep) -> ProductRead:
    product = ProductRead(id=uuid7(), created_at=datetime.now(UTC), **data.model_dump())
    store.add(product)
    return product


@router.get("")
def list_products(
    store: ProductStoreDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[ProductRead]:
    return store.list_first(limit)


@router.get("/{product_id}")
def read_product(product: ExistingProduct) -> ProductRead:
    return product
