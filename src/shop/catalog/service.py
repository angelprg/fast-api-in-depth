"""What can be done with products. Knows the database, but nothing about HTTP.

These functions flush, so that errors appear here, but never commit. The caller
decides when the whole piece of work is complete.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.errors import ProductNotFoundError, SlugTakenError
from shop.catalog.models import Product
from shop.catalog.schemas import ProductCreate, ProductUpdate


@contextmanager
def slug_must_be_free(slug: str) -> Iterator[None]:
    """Turn the database error for a duplicate slug into one of our own."""
    try:
        yield
    except IntegrityError as error:
        if "uq_products_slug" in str(error.orig):
            raise SlugTakenError(slug) from error
        raise


async def create_product(session: AsyncSession, data: ProductCreate) -> Product:
    product = Product(**data.model_dump())
    session.add(product)
    with slug_must_be_free(product.slug):
        await session.flush()
    return product


async def list_products(session: AsyncSession, limit: int) -> Sequence[Product]:
    # Ids are UUIDv7, which sort by creation time, so this puts the newest first.
    query = select(Product).order_by(Product.id.desc()).limit(limit)
    return (await session.scalars(query)).all()


async def get_product(session: AsyncSession, product_id: UUID) -> Product:
    product = await session.get(Product, product_id)
    if product is None:
        raise ProductNotFoundError(product_id)
    return product


async def update_product(
    session: AsyncSession, product: Product, data: ProductUpdate
) -> None:
    # `exclude_unset` keeps only what the client sent, so other fields stay as they are.
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(product, field, value)
    with slug_must_be_free(product.slug):
        await session.flush()


async def delete_product(session: AsyncSession, product: Product) -> None:
    await session.delete(product)
    await session.flush()
