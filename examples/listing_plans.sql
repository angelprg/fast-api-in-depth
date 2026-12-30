-- The queries behind GET /products, with the plan PostgreSQL chooses for each.
-- ANALYZE runs the query and shows real times next to the estimates.

\echo '1. The newest products'
EXPLAIN (ANALYZE, BUFFERS OFF)
SELECT * FROM products ORDER BY id DESC LIMIT 20;

\echo '2. The variants of the 20 products on a page'
EXPLAIN (ANALYZE, BUFFERS OFF)
SELECT * FROM product_variants
WHERE product_id IN (SELECT id FROM products ORDER BY id DESC LIMIT 20);

\echo '3. A small category'
EXPLAIN (ANALYZE, BUFFERS OFF)
SELECT * FROM products
WHERE category_id = (SELECT id FROM categories WHERE slug = 'seed-50')
ORDER BY id DESC LIMIT 20;

\echo '4. A price that few variants have'
EXPLAIN (ANALYZE, BUFFERS OFF)
SELECT * FROM products
WHERE EXISTS (
    SELECT 1 FROM product_variants
    WHERE product_id = products.id AND price_minor <= 505
)
ORDER BY id DESC LIMIT 20;

\echo '5. Sorted by name'
EXPLAIN (ANALYZE, BUFFERS OFF)
SELECT * FROM products ORDER BY name, id LIMIT 20;

\echo '6. A page near the end, found by its position'
SELECT id AS last_id FROM products ORDER BY id LIMIT 1 OFFSET 1000 \gset
EXPLAIN (ANALYZE, BUFFERS OFF)
SELECT * FROM products WHERE id < :'last_id' ORDER BY id DESC LIMIT 20;

\echo '7. The same position, with an offset'
EXPLAIN (ANALYZE, BUFFERS OFF)
SELECT * FROM products ORDER BY id DESC LIMIT 20 OFFSET 199000;

\echo '8. A position in the middle, sorted by name'
EXPLAIN (ANALYZE, BUFFERS OFF)
SELECT * FROM products
WHERE (name, id) > ('Green', '00000000-0000-0000-0000-000000000000')
ORDER BY name, id LIMIT 20;
