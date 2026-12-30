from uuid import uuid7

import pytest
from conftest import FakeImageStorage
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient, Response

from shop.catalog.models import ProductVariant
from shop.media.formats import ImageFormat
from shop.media.service import MAX_BYTES
from shop.users.dependencies import require_staff

pytestmark = pytest.mark.usefixtures("everybody_is_staff")

PNG = b"\x89PNG\r\n\x1a\n" + b"pixels"


async def upload(client: AsyncClient, product_id: object, data: bytes) -> Response:
    # `files` sends a form, as a browser does. The name and the type are lies.
    files = {"file": ("shirt.gif", data, "image/gif")}
    return await client.post(f"/products/{product_id}/images", files=files)


@pytest.fixture
def images_url(shirt: ProductVariant) -> str:
    return f"/products/{shirt.product_id}/images"


async def test_an_image_is_uploaded_and_listed(
    client: AsyncClient,
    image_storage: FakeImageStorage,
    shirt: ProductVariant,
    images_url: str,
) -> None:
    uploaded = await upload(client, shirt.product_id, PNG)

    assert uploaded.status_code == 201
    assert (await client.get(images_url)).json() == [uploaded.json()]
    [(key, file)] = image_storage.files.items()
    assert file == (PNG, ImageFormat.PNG)
    assert uploaded.json()["url"].endswith(key)


async def test_an_image_can_be_deleted(
    client: AsyncClient,
    image_storage: FakeImageStorage,
    shirt: ProductVariant,
    images_url: str,
) -> None:
    image_id = (await upload(client, shirt.product_id, PNG)).json()["id"]

    assert (await client.delete(f"{images_url}/{image_id}")).status_code == 204
    assert (await client.delete(f"{images_url}/{image_id}")).status_code == 404

    assert image_storage.files == {}


@pytest.mark.parametrize(
    ("data", "status"),
    [(b"<html><script>", 415), (b"", 415), (PNG + bytes(MAX_BYTES), 413)],
)
async def test_other_files_are_refused(
    client: AsyncClient,
    image_storage: FakeImageStorage,
    shirt: ProductVariant,
    data: bytes,
    status: int,
) -> None:
    assert (await upload(client, shirt.product_id, data)).status_code == status
    assert image_storage.files == {}


async def test_a_stranger_cannot_send_huge_files(app: FastAPI) -> None:
    del app.dependency_overrides[require_staff]
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as stranger:
        small = await upload(stranger, uuid7(), PNG)
        huge = await upload(stranger, uuid7(), bytes(7 * 1024 * 1024))

    assert small.status_code == 401
    # The body was refused before anybody asked for a token.
    assert huge.status_code == 413


async def test_an_unknown_product_has_no_images(
    client: AsyncClient, image_storage: FakeImageStorage, shirt: ProductVariant
) -> None:
    # The id of a variant, not of a product.
    assert (await upload(client, shirt.id, PNG)).status_code == 404
    assert (await client.get(f"/products/{shirt.id}/images")).status_code == 404
    assert image_storage.files == {}
