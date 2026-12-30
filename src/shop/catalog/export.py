import csv
import io
from collections.abc import AsyncIterator, Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shop.catalog.models import Product, ProductVariant

COLUMNS = ("sku", "product", "variant", "price_minor")


def to_csv(rows: Iterable[Iterable[object]]) -> str:
    """The module `csv` writes to files. `StringIO` is a file in memory."""
    text = io.StringIO()
    csv.writer(text).writerows(rows)
    return text.getvalue()


async def export_variants(
    session: AsyncSession, rows: int = 1000
) -> AsyncIterator[str]:
    """Produce the price list as CSV, piece by piece. Only one piece is in memory."""
    query = (
        # Columns and not objects: nobody is going to change them.
        select(
            ProductVariant.sku,
            Product.name,
            ProductVariant.name,
            ProductVariant.price_minor,
        )
        .join(Product)
        .order_by(ProductVariant.sku)
        # PostgreSQL keeps the result, and sends this many rows at a time.
        .execution_options(yield_per=rows)
    )
    yield to_csv([COLUMNS])
    # `stream` instead of `execute`, which would first collect all rows.
    result = await session.stream(query)
    async for partition in result.partitions():
        yield to_csv(partition)
