"""Times GET /products with different parameters.

It uses only the standard library, so it can run inside the API container:
docker compose exec -T api python - < examples/time_listing.py
"""

import statistics
import time
from urllib.request import urlopen

QUERIES = ["", "category=seed-50", "max_price=505", "sort=name", "offset=199000"]


def median_ms(url: str, repeat: int = 20) -> float:
    times = []
    for _ in range(repeat):
        start = time.perf_counter()
        urlopen(url).read()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times)


if __name__ == "__main__":
    for query in QUERIES:
        ms = median_ms(f"http://127.0.0.1:8000/products?{query}")
        print(f"{query or 'no parameters':20}{ms:6.1f} ms")
