from typing import Annotated

from fastapi import APIRouter, Query, status

from shop.catalog import service
from shop.catalog.dependencies import ExistingProduct
from shop.catalog.schemas import ProductCreate, ProductRead, ProductUpdate
from shop.database import SessionDep

router = APIRouter(prefix="/products", tags=["products"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_product(data: ProductCreate, session: SessionDep) -> ProductRead:
    product = await service.create_product(session, data)
    await session.commit()
    return ProductRead.model_validate(product)


@router.get("")
async def list_products(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[ProductRead]:
    products = await service.list_products(session, limit)
    return [ProductRead.model_validate(product) for product in products]


@router.get("/{product_id}")
async def read_product(product: ExistingProduct) -> ProductRead:
    return ProductRead.model_validate(product)


@router.patch("/{product_id}")
async def update_product(
    product: ExistingProduct, data: ProductUpdate, session: SessionDep
) -> ProductRead:
    await service.update_product(session, product, data)
    await session.commit()
    return ProductRead.model_validate(product)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(product: ExistingProduct, session: SessionDep) -> None:
    await service.delete_product(session, product)
    await session.commit()
