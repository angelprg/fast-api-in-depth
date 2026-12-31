from collections.abc import AsyncIterator, Sequence
from functools import partial
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog import service
from shop.catalog.dependencies import ExistingProduct, UnchangedProduct, etag
from shop.catalog.export import export_variants
from shop.catalog.models import Product
from shop.catalog.page_cache import PageCacheDep
from shop.catalog.ports import ProductImages, ProductImagesDep
from shop.catalog.schemas import (
    CategoryCreate,
    CategoryRead,
    ListedProduct,
    ProductCreate,
    ProductQuery,
    ProductRead,
    ProductUpdate,
    SearchQuery,
    SearchResults,
    Slug,
    VariantCreate,
    VariantRead,
)
from shop.database import ReadingSessionDep, SessionDep, StreamingSessionDep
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
async def list_categories(session: ReadingSessionDep) -> list[CategoryRead]:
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


async def with_images(
    session: AsyncSession, images: ProductImages, products: Sequence[Product]
) -> list[ListedProduct]:
    # One question for the whole list, and not one for each product.
    urls = await images.first_urls(session, [product.id for product in products])
    return [
        ListedProduct(
            **ProductRead.model_validate(product).model_dump(),
            image_url=urls.get(product.id),
        )
        for product in products
    ]


@router.get("")
async def list_products(
    session: ReadingSessionDep,
    images: ProductImagesDep,
    filters: Annotated[ProductQuery, Query()],
) -> Page[ListedProduct]:
    products, next_cursor = await service.list_products(session, filters)
    return Page(
        items=await with_images(session, images, products),
        next_cursor=next_cursor,
    )


class CSVResponse(StreamingResponse):
    media_type = "text/csv"


def save_as_prices(response: Response) -> None:
    """Make browsers save the answer as a file instead of showing it."""
    response.headers["Content-Disposition"] = 'attachment; filename="prices.csv"'


# With `yield`, an endpoint returns its answer in pieces, while it is still working on
# the rest. The headers go first, so the function itself would be too late to set one.
@router.get(
    "/export",
    response_class=CSVResponse,
    dependencies=[StaffOnly, Depends(save_as_prices)],
)
async def export_prices(session: StreamingSessionDep) -> AsyncIterator[str]:
    """The prices of all variants as a CSV file."""
    async for piece in export_variants(session):
        yield piece


# This and `/export` must come before `/{product_id}`. FastAPI takes the first path that
# matches, and would otherwise read "search" as a product id.
@router.get("/search")
async def search_products(
    session: ReadingSessionDep,
    images: ProductImagesDep,
    search: Annotated[SearchQuery, Query()],
) -> SearchResults:
    products = await service.search_products(session, search)
    return SearchResults(items=await with_images(session, images, products))


# Two parts after `/products`, so it cannot be mistaken for the endpoint below.
@router.get("/by-slug/{slug}")
async def read_product_by_slug(slug: Slug, session: ReadingSessionDep) -> ProductRead:
    """For websites, whose addresses contain the slug and not the id."""
    return ProductRead.model_validate(await service.get_product_by_slug(session, slug))


# FastAPI sends a `Response` as it is, without looking at it. `response_model` still
# tells the documentation what is inside.
@router.get("/{product_id}", response_model=ProductRead)
async def read_product(
    product_id: UUID, session: SessionDep, cache: PageCacheDep
) -> Response:
    # `partial` is the call with its arguments. The cache only makes it if it has to.
    load = partial(service.get_product, session, product_id)
    return (await cache.get(product_id, load)).response()


@router.patch("/{product_id}", dependencies=[StaffOnly])
async def update_product(
    product: UnchangedProduct,
    data: ProductUpdate,
    session: SessionDep,
    cache: PageCacheDep,
    response: Response,
) -> ProductRead:
    await service.update_product(session, product, data)
    await session.commit()
    await cache.forget(product.id, older_than=product.version)
    response.headers["ETag"] = etag(product)
    return ProductRead.model_validate(product)


@router.delete(
    "/{product_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[StaffOnly]
)
async def delete_product(
    product: ExistingProduct, session: SessionDep, cache: PageCacheDep
) -> None:
    await service.delete_product(session, product)
    await session.commit()
    # There is no newer version, but the last one is outdated as well.
    await cache.forget(product.id, older_than=product.version + 1)


@router.post(
    "/{product_id}/variants",
    status_code=status.HTTP_201_CREATED,
    dependencies=[StaffOnly],
)
async def add_variant(
    product: ExistingProduct,
    data: VariantCreate,
    session: SessionDep,
    cache: PageCacheDep,
) -> VariantRead:
    variant = await service.add_variant(session, product, data)
    await session.commit()
    await cache.forget(product.id, older_than=product.version)
    return VariantRead.model_validate(variant)


@router.delete(
    "/{product_id}/variants/{variant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[StaffOnly],
)
async def remove_variant(
    product: ExistingProduct,
    variant_id: UUID,
    session: SessionDep,
    cache: PageCacheDep,
) -> None:
    await service.remove_variant(session, product, variant_id)
    await session.commit()
    await cache.forget(product.id, older_than=product.version)
