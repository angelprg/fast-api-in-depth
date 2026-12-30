from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from shop.catalog import service
from shop.catalog.dependencies import ExistingProduct
from shop.catalog.models import Product
from shop.catalog.schemas import (
    CategoryCreate,
    CategoryRead,
    ProductCreate,
    ProductRead,
    ProductUpdate,
    VariantCreate,
    VariantRead,
)
from shop.database import SessionDep

router = APIRouter(prefix="/products", tags=["products"])
category_router = APIRouter(prefix="/categories", tags=["categories"])


@category_router.post("", status_code=status.HTTP_201_CREATED)
async def create_category(data: CategoryCreate, session: SessionDep) -> CategoryRead:
    category = await service.create_category(session, data)
    await session.commit()
    return CategoryRead.model_validate(category)


@category_router.get("")
async def list_categories(session: SessionDep) -> list[CategoryRead]:
    categories = await service.list_categories(session)
    return [CategoryRead.model_validate(category) for category in categories]


@category_router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(category_id: UUID, session: SessionDep) -> None:
    await service.delete_category(session, category_id)
    await session.commit()


async def to_product_read(product: Product) -> ProductRead:
    # Related objects need a query, and queries need `await`. Once loaded, Pydantic can
    # read them like any other attribute.
    await product.awaitable_attrs.category
    await product.awaitable_attrs.variants
    return ProductRead.model_validate(product)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_product(data: ProductCreate, session: SessionDep) -> ProductRead:
    product = await service.create_product(session, data)
    await session.commit()
    return await to_product_read(product)


@router.get("")
async def list_products(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[ProductRead]:
    products = await service.list_products(session, limit)
    return [await to_product_read(product) for product in products]


@router.get("/{product_id}")
async def read_product(product: ExistingProduct) -> ProductRead:
    return await to_product_read(product)


@router.patch("/{product_id}")
async def update_product(
    product: ExistingProduct, data: ProductUpdate, session: SessionDep
) -> ProductRead:
    await service.update_product(session, product, data)
    await session.commit()
    return await to_product_read(product)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(product: ExistingProduct, session: SessionDep) -> None:
    await service.delete_product(session, product)
    await session.commit()


@router.post("/{product_id}/variants", status_code=status.HTTP_201_CREATED)
async def add_variant(
    product: ExistingProduct, data: VariantCreate, session: SessionDep
) -> VariantRead:
    variant = await service.add_variant(session, product, data)
    await session.commit()
    return VariantRead.model_validate(variant)


@router.delete(
    "/{product_id}/variants/{variant_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def remove_variant(
    product: ExistingProduct, variant_id: UUID, session: SessionDep
) -> None:
    await service.remove_variant(session, product, variant_id)
    await session.commit()
