import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from shop.config import Settings
from shop.main import create_app


def test_environment_variables_are_converted_to_the_field_type(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SHOP_DOCS_ENABLED", "false")

    # `is False` matters: the raw text "false" would count as true.
    assert Settings(_env_file=None).docs_enabled is False


def test_an_invalid_value_stops_the_application_from_starting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SHOP_DOCS_ENABLED", "maybe")

    with pytest.raises(ValidationError, match="docs_enabled"):
        create_app()


def test_documentation_can_be_turned_off() -> None:
    client = TestClient(create_app(Settings(_env_file=None, docs_enabled=False)))

    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_several_processes_need_a_common_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WEB_CONCURRENCY", "2")

    with pytest.raises(ValidationError, match="jwt_secret is required"):
        Settings(_env_file=None)

    monkeypatch.setenv("SHOP_JWT_SECRET", "x" * 32)
    assert Settings(_env_file=None).web_concurrency == 2
