"""What other modules may use. Everything else in this package is private."""

from collections.abc import Collection
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product, ProductVariant


# `slots` (Python 3.10) fixes the set of attributes, which saves memory and turns a
# misspelled name into an error. `frozen` forbids changes.
@dataclass(frozen=True, slots=True)
class VariantInfo:
    """What somebody who sells a variant needs to know about it."""

    sku: str
    name: str
    price_minor: int


async def find_variants(
    session: AsyncSession, variant_ids: Collection[UUID]
) -> dict[UUID, VariantInfo]:
    """Look up several variants at once. Unknown ids are missing from the result."""
    query = (
        select(ProductVariant, Product.name)
        .join(Product)
        .where(ProductVariant.id.in_(variant_ids))
    )
    return {
        variant.id: VariantInfo(
            sku=variant.sku,
            name=f"{product_name}, {variant.name}",
            price_minor=variant.price_minor,
        )
        for variant, product_name in await session.execute(query)
    }
