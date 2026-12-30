from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from shop.catalog import service
from shop.catalog.dependencies import ExistingProduct, UnchangedProduct, etag
from shop.catalog.schemas import (
    CategoryCreate,
    CategoryRead,
    ProductCreate,
    ProductQuery,
    ProductRead,
    ProductUpdate,
    SearchQuery,
    SearchResults,
    VariantCreate,
    VariantRead,
)
from shop.database import SessionDep
from shop.pagination import Page
from shop.users.dependencies import StaffOnly

router = APIRouter(prefix="/products", tags=["products"])
category_router = APIRouter(prefix="/categories", tags=["categories"])


@category_router.post("", status_code=status.HTTP_201_CREATED, dependencies=[StaffOnly])
async def create_category(data: CategoryCreate, session: SessionDep) -> CategoryRead:
    category = await service.create_category(session, data)
    await session.commit()
    return CategoryRead.model_validate(category)


@category_router.get("")
async def list_categories(session: SessionDep) -> list[CategoryRead]:
    categories = await service.list_categories(session)
    return [CategoryRead.model_validate(category) for category in categories]


@category_router.delete(
    "/{category_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[StaffOnly]
)
async def delete_category(category_id: UUID, session: SessionDep) -> None:
    await service.delete_category(session, category_id)
    await session.commit()


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[StaffOnly])
async def create_product(
    data: ProductCreate, session: SessionDep, response: Response
) -> ProductRead:
    product = await service.create_product(session, data)
    await session.commit()
    response.headers["ETag"] = etag(product)
    return ProductRead.model_validate(product)


@router.get("")
async def list_products(
    session: SessionDep, filters: Annotated[ProductQuery, Query()]
) -> Page[ProductRead]:
    products, next_cursor = await service.list_products(session, filters)
    return Page(
        items=[ProductRead.model_validate(product) for product in products],
        next_cursor=next_cursor,
    )


# This must come before `/{product_id}`. FastAPI takes the first path that matches, and
# would otherwise read "search" as a product id.
@router.get("/search")
async def search_products(
    session: SessionDep, search: Annotated[SearchQuery, Query()]
) -> SearchResults:
    products = await service.search_products(session, search)
    return SearchResults(
        items=[ProductRead.model_validate(product) for product in products]
    )


@router.get("/{product_id}")
async def read_product(product: ExistingProduct, response: Response) -> ProductRead:
    response.headers["ETag"] = etag(product)
    return ProductRead.model_validate(product)


@router.patch("/{product_id}", dependencies=[StaffOnly])
async def update_product(
    product: UnchangedProduct,
    data: ProductUpdate,
    session: SessionDep,
    response: Response,
) -> ProductRead:
    await service.update_product(session, product, data)
    await session.commit()
    response.headers["ETag"] = etag(product)
    return ProductRead.model_validate(product)


@router.delete(
    "/{product_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[StaffOnly]
)
async def delete_product(product: ExistingProduct, session: SessionDep) -> None:
    await service.delete_product(session, product)
    await session.commit()


@router.post(
    "/{product_id}/variants",
    status_code=status.HTTP_201_CREATED,
    dependencies=[StaffOnly],
)
async def add_variant(
    product: ExistingProduct, data: VariantCreate, session: SessionDep
) -> VariantRead:
    variant = await service.add_variant(session, product, data)
    await session.commit()
    return VariantRead.model_validate(variant)


@router.delete(
    "/{product_id}/variants/{variant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[StaffOnly],
)
async def remove_variant(
    product: ExistingProduct, variant_id: UUID, session: SessionDep
) -> None:
    await service.remove_variant(session, product, variant_id)
    await session.commit()
