"""Lets 20 customers order one piece of the same variant at the same moment.

Run it against your own API: `uv run python examples/race_for_stock.py $VARIANT`.
"""

import asyncio
import sys
from collections import Counter
from uuid import uuid4

import httpx2

CUSTOMERS = 20


async def log_in(client: httpx2.AsyncClient) -> dict[str, str]:
    email, password = f"{uuid4()}@example.com", "correct horse battery"
    await client.post("/users", json={"email": email, "password": password})
    form = {"username": email, "password": password}
    token = (await client.post("/auth/token", data=form)).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def main(variant_id: str, url: str) -> None:
    async with httpx2.AsyncClient(base_url=url, timeout=30) as client:
        customers = [await log_in(client) for _ in range(CUSTOMERS)]
        for headers in customers:
            item = {"variant_id": variant_id}
            await client.post("/cart/items", json=item, headers=headers)

        answers = await asyncio.gather(
            *(client.post("/orders", headers=headers) for headers in customers)
        )
        stock = (await client.get("/stock", params={"variant_id": variant_id})).json()

    count = Counter(answer.status_code for answer in answers)
    print(f"{count[201]} orders were accepted, {count[409]} were refused")
    print(f"{stock[0]['available']} pieces are still available")


if __name__ == "__main__":
    url = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8000"
    asyncio.run(main(sys.argv[1], url))
