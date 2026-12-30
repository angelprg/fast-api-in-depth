"""Simulates customers with Locust. See the README for how to run it.

The environment variable VARIANT names a variant that has plenty of stock.
"""

import os
from uuid import uuid4

# `task` marks what a simulated user does, again and again. Users wait in between.
from locust import HttpUser, constant, task


class Visitor(HttpUser):
    """Looks at the shop, and never buys anything."""

    wait_time = constant(0.1)

    @task
    def look_at_products(self) -> None:
        self.client.get("/products?limit=10")


class Buyer(HttpUser):
    """Orders one piece after the other."""

    wait_time = constant(0.1)
    # Always two of them, however many visitors there are.
    fixed_count = 2

    def on_start(self) -> None:
        email = f"{uuid4()}@example.com"
        password = "correct horse battery"
        self.client.post("/users", json={"email": email, "password": password})
        form = {"username": email, "password": password}
        token = self.client.post("/auth/token", data=form).json()["access_token"]
        self.client.headers["Authorization"] = f"Bearer {token}"

    @task
    def buy(self) -> None:
        self.client.post("/cart/items", json={"variant_id": os.environ["VARIANT"]})
        self.client.post("/orders")
