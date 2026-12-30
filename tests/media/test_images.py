from uuid import uuid7

import pytest
from conftest import FakeImageStorage
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient

from shop.catalog.models import ProductVariant

pytestmark = pytest.mark.usefixtures("everybody_is_staff")

PNG = b"\x89PNG\r\n\x1a\n" + b"pixels"


@pytest.fixture
def images_url(shirt: ProductVariant) -> str:
    return f"/products/{shirt.product_id}/images"


async def test_an_image_is_uploaded_and_added(
    client: AsyncClient, image_storage: FakeImageStorage, images_url: str
) -> None:
    permission = await client.post(
        f"{images_url}/uploads", json={"format": "image/png"}
    )
    assert permission.status_code == 201
    upload = permission.json()
    # This is what the browser does, without the API.
    image_storage.files[upload["fields"]["key"]] = PNG
    assert (await client.get(images_url)).json() == []

    added = await client.put(f"{images_url}/{upload['image_id']}")
    # The answer got lost, so the browser asks again.
    repeated = await client.put(f"{images_url}/{upload['image_id']}")

    assert added.status_code == repeated.status_code == 200
    assert added.json() == repeated.json()
    assert added.json()["url"].endswith(upload["fields"]["key"])
    assert (await client.get(images_url)).json() == [added.json()]


async def test_a_file_that_never_arrived_is_not_added(
    client: AsyncClient, images_url: str
) -> None:
    assert (await client.put(f"{images_url}/{uuid7()}")).status_code == 409


async def test_a_file_that_is_no_image_is_deleted(
    client: AsyncClient, image_storage: FakeImageStorage, images_url: str
) -> None:
    upload = await client.post(f"{images_url}/uploads", json={"format": "image/png"})
    image_storage.files[upload.json()["fields"]["key"]] = b"<html><script>"

    added = await client.put(f"{images_url}/{upload.json()['image_id']}")

    assert added.status_code == 415
    assert image_storage.files == {}


async def test_an_image_can_be_deleted(
    client: AsyncClient, image_storage: FakeImageStorage, images_url: str
) -> None:
    upload = await client.post(f"{images_url}/uploads", json={"format": "image/png"})
    image_storage.files[upload.json()["fields"]["key"]] = PNG
    image_url = f"{images_url}/{upload.json()['image_id']}"
    await client.put(image_url)

    assert (await client.delete(image_url)).status_code == 204
    assert (await client.delete(image_url)).status_code == 404

    assert image_storage.files == {}


async def test_an_unknown_product_has_no_images(client: AsyncClient) -> None:
    url = f"/products/{uuid7()}/images"
    upload = await client.post(f"{url}/uploads", json={"format": "image/png"})

    assert upload.status_code == 404
    assert (await client.put(f"{url}/{uuid7()}")).status_code == 404
    assert (await client.get(url)).status_code == 404


async def test_huge_requests_are_refused_before_they_are_read(app: FastAPI) -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as stranger:
        answer = await stranger.post("/auth/token", content=bytes(2 * 1024 * 1024))

    assert answer.status_code == 413
