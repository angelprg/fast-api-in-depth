"""A client that waits for one second, and then tries again, like many real ones.

Run it against an API with a slow mail server, so that the first answer comes too late:
`uv run python examples/impatient_client.py $VARIANT http://127.0.0.1:8001`.
"""

import asyncio
import sys
from uuid import uuid4

import httpx2
from race_for_stock import log_in


async def main(variant_id: str, url: str) -> None:
    async with httpx2.AsyncClient(base_url=url, timeout=30) as client:
        headers = await log_in(client)
        item = {"variant_id": variant_id}

        await client.post("/cart/items", json=item, headers=headers)
        print("The phone orders one shirt.")
        # Made up once for this order, and not for each attempt.
        order = headers | {"Idempotency-Key": str(uuid4())}
        try:
            await client.post("/orders", headers=order, timeout=1)
        except httpx2.TimeoutException:
            print("  No answer after 1 second. Did it work?")

        await client.post("/cart/items", json=item, headers=headers)
        print("On the laptop, another shirt is put into the cart, for later.")

        again = await client.post("/orders", headers=order)
        print(f"The phone tries again: {again.status_code}")

        orders = (await client.get("/orders", headers=headers)).json()
        print(f"The customer wanted 1 order, and has {len(orders)}.")


if __name__ == "__main__":
    url = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8000"
    asyncio.run(main(sys.argv[1], url))
