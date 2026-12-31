"""Finds out who is asking, also if our own website asks in the name of its visitor."""

import secrets
from ipaddress import ip_address
from typing import Annotated

from fastapi import Header, Request

from shop.config import SettingsDep


def get_client_address(
    request: Request,
    settings: SettingsDep,
    x_client_address: Annotated[str | None, Header(include_in_schema=False)] = None,
    x_storefront_secret: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> str:
    """Return the address of the visitor, and not the one of our website."""
    direct = request.client.host if request.client else "unknown"
    expected = settings.storefront_secret
    # Anybody can send a header. Only the secret shows that it comes from our website.
    if expected is None or x_client_address is None or x_storefront_secret is None:
        return direct
    # Takes the same time for every wrong secret. `==` stops at the first difference,
    # and an attacker could measure how much was right.
    if not secrets.compare_digest(
        x_storefront_secret.encode(), expected.get_secret_value().encode()
    ):
        return direct
    try:
        # One spelling for each address. IPv6 has several for the same one.
        return str(ip_address(x_client_address))
    except ValueError:
        return direct
