"""Uses the real storage, with a bucket of its own."""

from collections.abc import AsyncIterator

import pytest
from httpx2 import AsyncClient

from shop.config import Settings
from shop.media.errors import StorageError
from shop.media.formats import ImageFormat
from shop.media.storage import S3ImageStorage, connect_storage


@pytest.fixture
async def storage() -> AsyncIterator[S3ImageStorage]:
    settings = Settings(storage_bucket="images-test")
    async with connect_storage(settings) as storage:
        await storage.create_bucket()
        yield storage


async def test_everybody_can_load_a_saved_image(storage: S3ImageStorage) -> None:
    await storage.save("a/b", b"pixels", ImageFormat.PNG)

    async with AsyncClient() as anybody:
        image = await anybody.get(storage.url("a/b"))
        bucket = await anybody.get(storage.url(""))
        await storage.delete("a/b")
        deleted = await anybody.get(storage.url("a/b"))

    assert image.content == b"pixels"
    assert image.headers["Content-Type"] == "image/png"
    assert "immutable" in image.headers["Cache-Control"]
    assert bucket.status_code == 403
    # Not 404: a stranger does not even learn whether a file exists.
    assert deleted.status_code == 403


async def test_a_missing_bucket_is_reported(storage: S3ImageStorage) -> None:
    storage.bucket = "nothing-here"

    with pytest.raises(StorageError):
        await storage.save("a/b", b"pixels", ImageFormat.PNG)
