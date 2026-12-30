"""Keeps finished product pages in Redis, so that the next visitor gets them at once."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, Self
from uuid import UUID
from weakref import WeakValueDictionary

from fastapi import Depends, Request, Response
from redis.asyncio import Redis
from redis.exceptions import RedisError

from shop.catalog.dependencies import etag
from shop.catalog.models import Product
from shop.catalog.schemas import ProductRead

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProductPage:
    """An answer as it is sent, not the object that it was made of.

    Most of the work is loading the objects and turning them into JSON. A cache of
    objects would save only the first half.
    """

    etag: str
    body: bytes

    @classmethod
    def of(cls, product: Product) -> Self:
        body = ProductRead.model_validate(product).model_dump_json()
        return cls(etag(product), body.encode())

    def response(self) -> Response:
        headers = {"ETag": self.etag}
        return Response(self.body, media_type="application/json", headers=headers)


# Saves a page, unless Redis already knows a newer one. Redis runs a script as a whole,
# so nobody can change the entry between the question and the answer.
SAVE_IF_NEWER = """
local saved = redis.call('GET', KEYS[1])
if saved and tonumber(string.match(saved, '%d+')) > tonumber(ARGV[1]) then
    return
end
redis.call('SET', KEYS[1], ARGV[2], 'PX', ARGV[3])
"""


class PageCache:
    """A shop without this cache is slower, but works. So no error leaves this class."""

    def __init__(self, redis: Redis, duration: timedelta) -> None:
        self.redis = redis
        self.duration = duration
        self.save_if_newer = redis.register_script(SAVE_IF_NEWER)
        # Forgets a lock as soon as nobody is holding it or waiting for it.
        self.locks = WeakValueDictionary[UUID, asyncio.Lock]()

    async def get(
        self, product_id: UUID, load: Callable[[], Awaitable[Product]]
    ) -> ProductPage:
        if not self.duration:
            return ProductPage.of(await load())
        if page := await self.read(product_id):
            return page
        # When a popular page is missing, hundreds of visitors notice it at the same
        # time. One of them creates it, and the others wait for the result.
        async with self.locks.setdefault(product_id, asyncio.Lock()):
            if page := await self.read(product_id):
                return page
            product = await load()
            page = ProductPage.of(product)
            await self.write(product_id, product.version, page.body)
            return page

    async def forget(self, product_id: UUID, older_than: int) -> None:
        """Call this after the commit. Before, others could not see the change yet.

        This does not delete the entry, but replaces it with a note: the version, and no
        page. Somebody who has read the old product just before cannot save it anymore.
        """
        await self.write(product_id, older_than, b"")

    async def read(self, product_id: UUID) -> ProductPage | None:
        try:
            saved = await self.redis.get(self.key(product_id))
        except RedisError:
            logger.warning("Cannot read from the cache", exc_info=True)
            return None
        # The client could also return text, if it was told to. Ours returns bytes.
        if not isinstance(saved, bytes):
            return None
        # The first line is the version, and the rest is the answer.
        tag, _, body = saved.partition(b"\n")
        return ProductPage(tag.decode(), body) if body else None

    async def write(self, product_id: UUID, version: int, body: bytes) -> None:
        if not self.duration:
            return
        value = f'"{version}"\n'.encode() + body
        # Redis deletes it after this time. So the cache cannot grow forever, and no
        # mistake lasts longer.
        milliseconds = self.duration // timedelta(milliseconds=1)
        arguments: list[int | bytes] = [version, value, milliseconds]
        try:
            await self.save_if_newer([self.key(product_id)], arguments)
        except RedisError:
            logger.warning("Cannot write to the cache", exc_info=True)

    @staticmethod
    def key(product_id: UUID) -> str:
        return f"product-page:{product_id}"


def get_page_cache(request: Request) -> PageCache:
    cache: PageCache = request.app.state.page_cache
    return cache


PageCacheDep = Annotated[PageCache, Depends(get_page_cache)]
