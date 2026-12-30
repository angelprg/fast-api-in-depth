"""An adapter for the port `ImageStorage`: any server that speaks the S3 protocol."""

import json
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from datetime import timedelta
from typing import TYPE_CHECKING

from aiobotocore.config import AioConfig
from aiobotocore.session import get_session
from botocore.exceptions import BotoCoreError, ClientError

from shop.config import Settings
from shop.media.errors import StorageError
from shop.media.formats import ImageFormat
from shop.media.ports import UploadForm

MAX_BYTES = 5 * 1024 * 1024
UPLOAD_TIME = timedelta(minutes=10)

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

    async def permit_upload(self, key: str, image_format: ImageFormat) -> UploadForm:
        fields = {
            # Even if the file is something else, browsers will treat it as an image.
            "Content-Type": image_format.value,
            # A new image gets a new key, so nobody ever has to ask again.
            "Cache-Control": "public, max-age=31536000, immutable",
        }
        # Only calculates a signature. Nothing is sent to the storage.
        form = await self.client.generate_presigned_post(
            self.bucket,
            key,
            Fields=fields,
            Conditions=[
                *({name: value} for name, value in fields.items()),
                ["content-length-range", 1, MAX_BYTES],
            ],
            ExpiresIn=int(UPLOAD_TIME.total_seconds()),
        )
        # The form contains the address that we use, but the browser needs the public
        # one. The signature does not cover it.
        return UploadForm(f"{self.public_url}/{self.bucket}", form["fields"])

    async def first_bytes(self, key: str) -> bytes | None:
        with storage_errors():
            try:
                file = await self.client.get_object(
                    Bucket=self.bucket, Key=key, Range="bytes=0-15"
                )
            except self.client.exceptions.NoSuchKey:
                return None
            async with file["Body"] as body:
                return await body.read()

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
            # For forms, the library still defaults to an old method based on SHA-1.
            signature_version="s3v4",
            # The bucket becomes part of the path, and not of the host name.
            s3={"addressing_style": "path"},
        ),
    ) as client:
        yield S3ImageStorage(client, settings)
