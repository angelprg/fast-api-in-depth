"""Uses the real storage, with a bucket of its own."""

from collections.abc import AsyncIterator

import pytest
from httpx2 import AsyncClient, Response

from shop.config import Settings
from shop.media.errors import StorageError
from shop.media.formats import ImageFormat
from shop.media.storage import MAX_BYTES, S3ImageStorage, connect_storage


@pytest.fixture
async def storage() -> AsyncIterator[S3ImageStorage]:
    settings = Settings(storage_bucket="images-test")
    async with connect_storage(settings) as storage:
        await storage.create_bucket()
        yield storage


async def upload(storage: S3ImageStorage, data: bytes, **changes: str) -> Response:
    """Do what a browser does with a form."""
    form = await storage.permit_upload("a/b", ImageFormat.PNG)
    async with AsyncClient() as browser:
        return await browser.post(
            form.url, data=form.fields | changes, files={"file": data}
        )


async def test_everybody_can_load_an_uploaded_image(storage: S3ImageStorage) -> None:
    assert (await upload(storage, b"sixteen bytes and more")).status_code == 204

    assert await storage.first_bytes("a/b") == b"sixteen bytes an"
    async with AsyncClient() as anybody:
        image = await anybody.get(storage.url("a/b"))
        bucket = await anybody.get(storage.url(""))
        await storage.delete("a/b")
        deleted = await anybody.get(storage.url("a/b"))

    assert image.content == b"sixteen bytes and more"
    assert image.headers["Content-Type"] == "image/png"
    assert "immutable" in image.headers["Cache-Control"]
    assert bucket.status_code == 403
    # Not 404: a stranger does not even learn whether a file exists.
    assert deleted.status_code == 403
    assert await storage.first_bytes("a/b") is None


@pytest.mark.parametrize(
    "changes", [{"key": "somebody/else"}, {"Content-Type": "text/html"}]
)
async def test_the_permission_cannot_be_changed(
    storage: S3ImageStorage, changes: dict[str, str]
) -> None:
    assert (await upload(storage, b"pixels", **changes)).status_code == 403


async def test_large_files_are_refused(storage: S3ImageStorage) -> None:
    answer = await upload(storage, bytes(MAX_BYTES + 1))

    assert answer.status_code == 400
    assert "EntityTooLarge" in answer.text


async def test_a_missing_bucket_is_reported(storage: S3ImageStorage) -> None:
    storage.bucket = "nothing-here"

    with pytest.raises(StorageError):
        await storage.first_bytes("a/b")
