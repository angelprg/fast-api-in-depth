"""Keeps finished product pages in Redis, so that the next visitor gets them at once."""

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, Self
from uuid import UUID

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


class PageCache:
    """A shop without this cache is slower, but works. So no error leaves this class."""

    def __init__(self, redis: Redis, duration: timedelta) -> None:
        self.redis = redis
        self.duration = duration

    async def get(self, product_id: UUID) -> ProductPage | None:
        if not self.duration:
            return None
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
        return ProductPage(tag.decode(), body)

    async def save(self, product_id: UUID, page: ProductPage) -> None:
        if not self.duration:
            return
        value = page.etag.encode() + b"\n" + page.body
        try:
            # Redis deletes it after this time. So the cache cannot grow forever, and no
            # mistake lasts longer.
            await self.redis.set(self.key(product_id), value, ex=self.duration)
        except RedisError:
            logger.warning("Cannot write to the cache", exc_info=True)

    @staticmethod
    def key(product_id: UUID) -> str:
        return f"product-page:{product_id}"


def get_page_cache(request: Request) -> PageCache:
    cache: PageCache = request.app.state.page_cache
    return cache


PageCacheDep = Annotated[PageCache, Depends(get_page_cache)]
