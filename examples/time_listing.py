"""Times GET /products with different parameters.

It uses only the standard library, so it can run inside the API container:
docker compose exec -T api python - < examples/time_listing.py
"""

import json
import statistics
import time
from base64 import urlsafe_b64encode
from urllib.request import urlopen

URL = "http://127.0.0.1:8000/products"
QUERIES = ["", "category=seed-50", "max_price=505", "sort=name"]


def median_ms(url: str, repeat: int = 20) -> float:
    times = []
    for _ in range(repeat):
        start = time.perf_counter()
        urlopen(url).read()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times)


def cursor_near_the_end() -> str:
    """A position 100 products before the end of the newest-first list."""
    oldest = json.load(urlopen(f"{URL}?sort=oldest&limit=100"))["items"][-1]
    position = {"sort": "newest", "name": oldest["name"], "id": oldest["id"]}
    return urlsafe_b64encode(json.dumps(position).encode()).decode()


if __name__ == "__main__":
    for query in QUERIES:
        print(f"{query or 'no parameters':20}{median_ms(f'{URL}?{query}'):6.1f} ms")
    late_page = median_ms(f"{URL}?cursor={cursor_near_the_end()}")
    print(f"{'near the end':20}{late_page:6.1f} ms")
