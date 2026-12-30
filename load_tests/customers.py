"""Simulates customers with Locust. See the README for how to run it.

The environment variable VARIANT contains the ids of variants with plenty of stock,
separated by commas. BUYERS is the number of people who order, 2 by default.
"""

import os
import random
from itertools import cycle
from uuid import uuid4

# `task` marks what a simulated user does, again and again. Users wait in between.
from locust import HttpUser, constant, task

# Each buyer takes the next one.
variants = cycle(os.environ.get("VARIANT", "").split(","))


class Visitor(HttpUser):
    """Looks at the shop, and never buys anything."""

    wait_time = constant(0.1)

    @task
    def look_at_products(self) -> None:
        self.client.get("/products?limit=10")


class Shopper(HttpUser):
    """Uses the shop as most people do: looks around, searches, and opens products."""

    wait_time = constant(0.1)

    def on_start(self) -> None:
        page = self.client.get("/products?limit=100").json()
        self.products = [product["id"] for product in page["items"]]
        self.categories = [
            each["slug"] for each in self.client.get("/categories").json()
        ]

    # The number is a weight: ten of these for two searches.
    @task(10)
    def open_product(self) -> None:
        # Few products are popular, and many are not. `name` groups them in the result.
        position = min(int(random.paretovariate(1)), len(self.products)) - 1
        self.client.get(f"/products/{self.products[position]}", name="/products/{id}")

    @task(5)
    def look_at_newest(self) -> None:
        self.client.get("/products?limit=20")

    @task(3)
    def look_at_category(self) -> None:
        category = random.choice(self.categories)
        self.client.get(
            f"/products?limit=20&category={category}", name="/products?category="
        )

    @task(2)
    def search(self) -> None:
        words = random.choice(["wool scarf", "red shirt", "leather bag", "silk"])
        self.client.get(f"/products/search?q={words}", name="/products/search")


class Buyer(HttpUser):
    """Orders one piece after the other."""

    wait_time = constant(0.1)
    # Always the same number, however many visitors there are.
    fixed_count = int(os.environ.get("BUYERS", "2"))

    def on_start(self) -> None:
        self.variant = next(variants)
        email = f"{uuid4()}@example.com"
        password = "correct horse battery"
        self.client.post("/users", json={"email": email, "password": password})
        form = {"username": email, "password": password}
        token = self.client.post("/auth/token", data=form).json()["access_token"]
        self.client.headers["Authorization"] = f"Bearer {token}"

    @task
    def buy(self) -> None:
        self.client.post("/cart/items", json={"variant_id": self.variant})
        self.client.post("/orders")
