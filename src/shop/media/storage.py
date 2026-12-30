"""An adapter for the port `ImageStorage`: any server that speaks the S3 protocol."""

import json
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import TYPE_CHECKING

from aiobotocore.config import AioConfig
from aiobotocore.session import get_session
from botocore.exceptions import BotoCoreError, ClientError

from shop.config import Settings
from shop.media.errors import StorageError
from shop.media.formats import ImageFormat

# These types are only installed for development. At runtime, this is False.
if TYPE_CHECKING:
    from types_aiobotocore_s3 import S3Client


@contextmanager
def storage_errors() -> Iterator[None]:
    try:
        yield
    except (BotoCoreError, ClientError) as error:
        raise StorageError from error


class S3ImageStorage:
    def __init__(self, client: S3Client, settings: Settings) -> None:
        self.client = client
        self.bucket = settings.storage_bucket
        self.public_url = str(settings.storage_public_url).rstrip("/")

    async def save(self, key: str, data: bytes, image_format: ImageFormat) -> None:
        with storage_errors():
            await self.client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=data,
                ContentType=image_format,
                # A new image gets a new key, so nobody ever has to ask again.
                CacheControl="public, max-age=31536000, immutable",
            )

    async def delete(self, key: str) -> None:
        with storage_errors():
            await self.client.delete_object(Bucket=self.bucket, Key=key)

    def url(self, key: str) -> str:
        return f"{self.public_url}/{self.bucket}/{key}"

    async def create_bucket(self) -> None:
        """Prepare the storage. Everybody may read images, but not list them."""
        await self.client.create_bucket(Bucket=self.bucket)
        read = {
            "Effect": "Allow",
            "Principal": "*",
            "Action": ["s3:GetObject"],
            "Resource": [f"arn:aws:s3:::{self.bucket}/*"],
        }
        policy = json.dumps({"Version": "2012-10-17", "Statement": [read]})
        await self.client.put_bucket_policy(Bucket=self.bucket, Policy=policy)


@asynccontextmanager
async def connect_storage(settings: Settings) -> AsyncIterator[S3ImageStorage]:
    async with get_session().create_client(
        "s3",
        endpoint_url=str(settings.storage_url),
        aws_access_key_id=settings.storage_access_key,
        aws_secret_access_key=settings.storage_secret_key.get_secret_value(),
        # The protocol wants a region. Servers other than Amazon's ignore it.
        region_name="us-east-1",
        config=AioConfig(
            connect_timeout=2,
            read_timeout=10,
            # The bucket becomes part of the path, and not of the host name.
            s3={"addressing_style": "path"},
        ),
    ) as client:
        yield S3ImageStorage(client, settings)
