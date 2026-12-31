"""What can be done with the catalog. Knows the database, but nothing about HTTP.

These functions flush, so that errors appear here, but never commit. The caller
decides when the whole piece of work is complete.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, and_, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload
from sqlalchemy.orm.attributes import flag_modified

from shop.catalog.errors import (
    CategoryInUseError,
    CategoryNotFoundError,
    ProductNotFoundError,
    ProductSlugNotFoundError,
    SkuTakenError,
    SlugTakenError,
    UnknownCategoryError,
    VariantNotFoundError,
)
from shop.catalog.models import Category, Product, ProductVariant
from shop.catalog.schemas import (
    CategoryCreate,
    ProductCreate,
    ProductPosition,
    ProductQuery,
    ProductSort,
    ProductUpdate,
    SearchQuery,
    VariantCreate,
)
from shop.database import constraint_errors
from shop.pagination import InvalidCursorError, decode_cursor, encode_cursor

# What a response needs to know about a product, loaded in a fixed number of queries.
WITH_DETAILS = (joinedload(Product.category), selectinload(Product.variants))


# Clients choose a name, never a column. Every order ends with the unique id, because
# products with equal names would otherwise come back in a random order.
SORT_ORDERS: dict[ProductSort, tuple[ColumnElement[Any], ...]] = {
    ProductSort.NEWEST: (Product.id.desc(),),
    ProductSort.OLDEST: (Product.id.asc(),),
    ProductSort.NAME: (Product.name.asc(), Product.id.asc()),
}


async def create_category(session: AsyncSession, data: CategoryCreate) -> Category:
    category = Category(**data.model_dump())
    session.add(category)
    with constraint_errors({"uq_categories_slug": SlugTakenError(category.slug)}):
        await session.flush()
    return category


async def list_categories(session: AsyncSession) -> Sequence[Category]:
    return (await session.scalars(select(Category).order_by(Category.name))).all()


async def delete_category(session: AsyncSession, category_id: UUID) -> None:
    category = await session.get(Category, category_id)
    if category is None:
        raise CategoryNotFoundError(category_id)
    await session.delete(category)
    with constraint_errors({"fk_products_category_id": CategoryInUseError()}):
        await session.flush()


async def flush_product(session: AsyncSession, product: Product) -> None:
    with constraint_errors(
        {
            "uq_products_slug": SlugTakenError(product.slug),
            "fk_products_category_id": UnknownCategoryError(product.category_id),
        }
    ):
        await session.flush()
    # Nothing is loaded yet for a new product, and an update may change the category.
    await session.refresh(product, ["category", "variants"])


async def create_product(session: AsyncSession, data: ProductCreate) -> Product:
    product = Product(**data.model_dump())
    session.add(product)
    await flush_product(session, product)
    return product


def matching(filters: ProductQuery) -> list[ColumnElement[bool]]:
    """The conditions that a product has to meet."""
    conditions: list[ColumnElement[bool]] = []
    if filters.category is not None:
        # A subquery with one value, unlike EXISTS, tells the planner that a single
        # category is meant, so it can read the products in the order of the index.
        category_id = select(Category.id).where(Category.slug == filters.category)
        conditions.append(Product.category_id == category_id.scalar_subquery())

    # Collected first, so that one and the same variant has to meet both limits.
    price_limits: list[ColumnElement[bool]] = []
    if filters.min_price is not None:
        price_limits.append(ProductVariant.price_minor >= filters.min_price)
    if filters.max_price is not None:
        price_limits.append(ProductVariant.price_minor <= filters.max_price)
    if price_limits:
        conditions.append(Product.variants.any(and_(*price_limits)))

    return conditions


def after(position: ProductPosition) -> ColumnElement[bool]:
    """The condition for everything that comes after a position in its sort order."""
    match position.sort:
        case ProductSort.NEWEST:
            return Product.id < position.id
        case ProductSort.OLDEST:
            return Product.id > position.id
        case ProductSort.NAME:
            # Compares like words in a dictionary: by name, then by id if equal.
            last = (position.name, position.id)
            return tuple_(Product.name, Product.id) > last


async def list_products(
    session: AsyncSession, filters: ProductQuery
) -> tuple[Sequence[Product], str | None]:
    """Return one page of products, and the cursor of the next page."""
    conditions = matching(filters)
    if filters.cursor is not None:
        position = decode_cursor(filters.cursor, ProductPosition)
        if position.sort != filters.sort:
            raise InvalidCursorError
        conditions.append(after(position))

    query = (
        select(Product)
        .where(*conditions)
        .order_by(*SORT_ORDERS[filters.sort])
        # One more than needed, to find out whether there is a next page.
        .limit(filters.limit + 1)
        .options(*WITH_DETAILS)
    )
    products = (await session.scalars(query)).all()
    if len(products) <= filters.limit:
        return products, None

    page = products[: filters.limit]
    last = page[-1]
    position = ProductPosition(sort=filters.sort, name=last.name, id=last.id)
    return page, encode_cursor(position)


async def search_products(
    session: AsyncSession, search: SearchQuery
) -> Sequence[Product]:
    # Understands what people know from search engines: "exact words", or, and -without.
    words = func.websearch_to_tsquery("english", search.q)
    query = (
        select(Product)
        .where(Product.search_vector.bool_op("@@")(words))
        .order_by(func.ts_rank(Product.search_vector, words).desc(), Product.id.desc())
        .limit(search.limit)
        .options(*WITH_DETAILS)
    )
    return (await session.scalars(query)).all()


async def get_product(session: AsyncSession, product_id: UUID) -> Product:
    product = await session.get(Product, product_id, options=WITH_DETAILS)
    if product is None:
        raise ProductNotFoundError(product_id)
    return product


async def get_product_by_slug(session: AsyncSession, slug: str) -> Product:
    query = select(Product).where(Product.slug == slug).options(*WITH_DETAILS)
    product = (await session.scalars(query)).one_or_none()
    if product is None:
        raise ProductSlugNotFoundError(slug)
    return product


async def update_product(
    session: AsyncSession, product: Product, data: ProductUpdate
) -> None:
    # `exclude_unset` keeps only what the client sent, so other fields stay as they are.
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(product, field, value)
    await flush_product(session, product)


async def delete_product(session: AsyncSession, product: Product) -> None:
    await session.delete(product)
    await session.flush()


def touch(product: Product) -> None:
    """Make a new version, although no column of the product itself has changed."""
    flag_modified(product, "name")


async def add_variant(
    session: AsyncSession, product: Product, data: VariantCreate
) -> ProductVariant:
    variant = ProductVariant(**data.model_dump())
    product.variants.append(variant)
    touch(product)
    with constraint_errors({"uq_product_variants_sku": SkuTakenError(variant.sku)}):
        await session.flush()
    return variant


async def remove_variant(
    session: AsyncSession, product: Product, variant_id: UUID
) -> None:
    for variant in product.variants:
        if variant.id == variant_id:
            product.variants.remove(variant)
            touch(product)
            await session.flush()
            return
    raise VariantNotFoundError(variant_id)
