"""Prepares the storage for images. It does no harm to run this again.

Run it with `python -m shop.create_bucket`.
"""

import asyncio

from shop.config import Settings
from shop.media.storage import connect_storage


async def create_bucket(settings: Settings) -> None:
    async with connect_storage(settings) as storage:
        await storage.create_bucket()


if __name__ == "__main__":
    asyncio.run(create_bucket(Settings()))
