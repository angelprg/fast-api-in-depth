"""Times GET /products/search. Run it inside the API container:
docker compose exec -T api python - < examples/time_search.py
"""

import statistics
import time
from urllib.request import urlopen

for text in ["shirt", "red+wool+coat", "unicorn"]:
    times = []
    for _ in range(20):
        start = time.perf_counter()
        urlopen(f"http://127.0.0.1:8000/products/search?q={text}").read()
        times.append((time.perf_counter() - start) * 1000)
    print(f"{text:15}{statistics.median(times):6.1f} ms")
