-- The query behind GET /products/search, for a common, a precise and a missing word.

\echo '1. A common word'
EXPLAIN (ANALYZE, BUFFERS OFF)
SELECT * FROM products, websearch_to_tsquery('english', 'shirt') AS words
WHERE search_vector @@ words
ORDER BY ts_rank(search_vector, words) DESC, id DESC LIMIT 20;

\echo '2. Three words'
EXPLAIN (ANALYZE, BUFFERS OFF)
SELECT * FROM products, websearch_to_tsquery('english', 'red wool coat') AS words
WHERE search_vector @@ words
ORDER BY ts_rank(search_vector, words) DESC, id DESC LIMIT 20;

\echo '3. A word that no product contains'
EXPLAIN (ANALYZE, BUFFERS OFF)
SELECT * FROM products, websearch_to_tsquery('english', 'unicorn') AS words
WHERE search_vector @@ words
ORDER BY ts_rank(search_vector, words) DESC, id DESC LIMIT 20;
