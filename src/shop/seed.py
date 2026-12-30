"""Fills the database with made-up products, to see how queries behave at scale.

Run it with `python -m shop.seed --products 200000`.
"""

import argparse
import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from shop.config import Settings

# Plain SQL, because the database creates the rows itself. Sending 200,000 objects
# from Python would take many times longer. `setseed` makes `random()` repeatable.
STATEMENTS = [
    "SELECT setseed(0.42)",
    """
    INSERT INTO categories (id, name, slug)
    SELECT uuidv7(), 'Seed category ' || n, 'seed-' || n
    FROM generate_series(1, 50) AS n
    """,
    # The first 100 products go to category 50, and to no other. It is small and old.
    """
    INSERT INTO products (id, name, slug, description, category_id)
    SELECT uuidv7(),
           initcap(colour || ' ' || material || ' ' || thing || ' ' || n),
           'seed-' || n,
           'A ' || thing || ' made of ' || material || ', in ' || colour || '.',
           (SELECT id FROM categories WHERE slug = 'seed-' || category)
    FROM (
        SELECT n,
               (ARRAY['red', 'blue', 'green', 'black', 'white'])
                   [1 + floor(random() * 5)::int] AS colour,
               (ARRAY['cotton', 'wool', 'linen', 'leather', 'silk'])
                   [1 + floor(random() * 5)::int] AS material,
               (ARRAY['shirt', 'jacket', 'scarf', 'hat', 'bag', 'shoe', 'belt',
                      'glove', 'sock', 'coat'])
                   [1 + floor(random() * 10)::int] AS thing,
               CASE WHEN n <= 100 THEN 50 ELSE 1 + floor(random() * 49)::int END
                   AS category
        FROM generate_series(1, :products) AS n
        ORDER BY n
    ) AS generated
    """,
    # Two variants each, from 5 to 205 euros.
    """
    INSERT INTO product_variants (id, product_id, sku, label, price_minor)
    SELECT uuidv7(), id, upper(slug) || '-' || size, 'Size ' || size,
           500 + floor(random() * 20000)::int
    FROM products CROSS JOIN (VALUES ('S'), ('M')) AS sizes (size)
    WHERE slug LIKE 'seed-%'
    """,
]


async def seed(connection: AsyncConnection, products: int) -> None:
    for statement in STATEMENTS:
        parameters = {"products": products} if ":products" in statement else {}
        await connection.execute(text(statement), parameters)


async def main(products: int) -> None:
    engine = create_async_engine(str(Settings().database_url))
    async with engine.begin() as connection:
        await seed(connection, products)
        # Collect statistics now. The planner needs them to choose good plans.
        await connection.execute(text("ANALYZE"))
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--products", type=int, default=200_000)
    asyncio.run(main(parser.parse_args().products))
