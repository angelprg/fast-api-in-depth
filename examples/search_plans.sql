-- The query behind GET /products/search, for a common and for a missing word.

\echo '1. A common word'
EXPLAIN (ANALYZE, BUFFERS OFF)
SELECT * FROM products
WHERE name ILIKE '%shirt%' OR description ILIKE '%shirt%'
ORDER BY id DESC LIMIT 20;

\echo '2. A word that no product contains'
EXPLAIN (ANALYZE, BUFFERS OFF)
SELECT * FROM products
WHERE name ILIKE '%unicorn%' OR description ILIKE '%unicorn%'
ORDER BY id DESC LIMIT 20;
