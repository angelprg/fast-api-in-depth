"""One customer sends the same order from eight devices at the same moment.

Run it against your own API: `uv run python examples/race_for_orders.py $VARIANT`.
"""

import asyncio
import sys

import httpx2
from race_for_stock import log_in

DEVICES = 8


async def main(variant_id: str, url: str) -> None:
    async with httpx2.AsyncClient(base_url=url, timeout=30) as client:
        headers = await log_in(client)
        item = {"variant_id": variant_id}
        await client.post("/cart/items", json=item, headers=headers)
        # Opens the connections to the API, and those of the API to the database.
        # Otherwise some requests start late, and there may be no race at all.
        await asyncio.gather(
            *(client.get("/orders", headers=headers) for _ in range(DEVICES))
        )

        await asyncio.gather(
            *(client.post("/orders", headers=headers) for _ in range(DEVICES))
        )
        orders = (await client.get("/orders", headers=headers)).json()

    print(f"The customer has {len(orders)} open orders, and wanted one")


if __name__ == "__main__":
    url = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8000"
    asyncio.run(main(sys.argv[1], url))
