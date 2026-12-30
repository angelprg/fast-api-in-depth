"""What can be done with the catalog. Knows the database, but nothing about HTTP.

These functions flush, so that errors appear here, but never commit. The caller
decides when the whole piece of work is complete.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from shop.catalog.errors import (
    CategoryInUseError,
    CategoryNotFoundError,
    ProductNotFoundError,
    SkuTakenError,
    SlugTakenError,
    UnknownCategoryError,
    VariantNotFoundError,
)
from shop.catalog.models import Category, Product, ProductVariant
from shop.catalog.schemas import (
    CategoryCreate,
    ProductCreate,
    ProductUpdate,
    VariantCreate,
)
from shop.errors import ShopError


@contextmanager
def constraint_errors(errors: dict[str, ShopError]) -> Iterator[None]:
    """Turn the violation of a named constraint into one of our own errors."""
    try:
        yield
    except IntegrityError as error:
        for constraint, shop_error in errors.items():
            if f'"{constraint}"' in str(error.orig):
                raise shop_error from error
        raise


# What a response needs to know about a product, loaded in a fixed number of queries.
WITH_DETAILS = (joinedload(Product.category), selectinload(Product.variants))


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


async def list_products(session: AsyncSession, limit: int) -> Sequence[Product]:
    # Ids are UUIDv7, which sort by creation time, so this puts the newest first.
    query = (
        select(Product).options(*WITH_DETAILS).order_by(Product.id.desc()).limit(limit)
    )
    return (await session.scalars(query)).all()


async def get_product(session: AsyncSession, product_id: UUID) -> Product:
    product = await session.get(Product, product_id, options=WITH_DETAILS)
    if product is None:
        raise ProductNotFoundError(product_id)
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


async def add_variant(
    session: AsyncSession, product: Product, data: VariantCreate
) -> ProductVariant:
    variant = ProductVariant(**data.model_dump())
    product.variants.append(variant)
    with constraint_errors({"uq_product_variants_sku": SkuTakenError(variant.sku)}):
        await session.flush()
    return variant


async def remove_variant(
    session: AsyncSession, product: Product, variant_id: UUID
) -> None:
    for variant in product.variants:
        if variant.id == variant_id:
            product.variants.remove(variant)
            await session.flush()
            return
    raise VariantNotFoundError(variant_id)
