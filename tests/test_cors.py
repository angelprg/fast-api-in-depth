import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from shop.config import Settings
from shop.main import create_app

SHOP_WEBSITE = "https://shop.example.com"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(_env_file=None, cors_origins=[SHOP_WEBSITE])))


def ask_permission(client: TestClient, origin: str, method: str) -> Response:
    """The preflight request that a browser sends before the real one."""
    return client.options(
        "/products",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )


def test_our_website_may_send_requests_with_a_token(client: TestClient) -> None:
    response = ask_permission(client, SHOP_WEBSITE, "POST")

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == SHOP_WEBSITE
    assert "authorization" in response.headers["access-control-allow-headers"].lower()


@pytest.mark.parametrize(
    ("origin", "method"),
    [
        ("https://evil.example.com", "POST"),
        ("http://shop.example.com", "POST"),
        ("https://shop.example.com:8443", "POST"),
        (SHOP_WEBSITE, "TRACE"),
    ],
)
def test_other_origins_and_methods_are_refused(
    client: TestClient, origin: str, method: str
) -> None:
    assert ask_permission(client, origin, method).status_code == 400


def test_the_server_answers_everybody_and_the_browser_decides(
    client: TestClient,
) -> None:
    response = client.get("/health", headers={"Origin": "https://evil.example.com"})

    # The request was carried out. Only the missing header stops the browser from
    # giving the answer to the script.
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
