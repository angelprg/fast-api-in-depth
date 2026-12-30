import secrets
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Request
from pydantic import (
    EmailStr,
    Field,
    HttpUrl,
    PositiveInt,
    PostgresDsn,
    RedisDsn,
    SecretStr,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Everything that may differ between environments, read once at startup.

    Each field is filled from, in order: an argument, an environment variable such as
    `SHOP_DOCS_ENABLED`, the `.env` file, and finally the default below.
    """

    # frozen: nothing can change a setting while the application is running.
    model_config = SettingsConfigDict(env_prefix="SHOP_", env_file=".env", frozen=True)

    app_name: str = "Shop API"
    docs_enabled: bool = True
    # `postgresql` is the database, and `asyncpg` the driver SQLAlchemy talks through.
    database_url: PostgresDsn = PostgresDsn(
        "postgresql+asyncpg://shop:shop@127.0.0.1:5432/shop"
    )
    # Connections that stay open, and how many more there may be at busy times. This is
    # for each process, and PostgreSQL allows 100 in total by default.
    database_pool_size: Annotated[int, Field(ge=1)] = 5
    database_max_overflow: Annotated[int, Field(ge=0)] = 10
    # How long a request waits for a free connection.
    database_pool_timeout: timedelta = timedelta(seconds=5)
    # The number at the end selects one of the separate databases inside Redis.
    redis_url: RedisDsn = RedisDsn("redis://127.0.0.1:6379/0")
    # The storage for images, as we reach it and as browsers do. In Docker, these are
    # different addresses. The defaults match the service in compose.yaml.
    storage_url: HttpUrl = HttpUrl("http://127.0.0.1:9000")
    storage_public_url: HttpUrl = HttpUrl("http://127.0.0.1:9000")
    storage_access_key: str = "shop"
    storage_secret_key: SecretStr = SecretStr("shop-secret")
    storage_bucket: str = "images"
    # The mail server. The default is the test server in compose.yaml.
    smtp_host: str = "127.0.0.1"
    smtp_port: int = 1025
    # For all the emails of one order together.
    mail_timeout: timedelta = timedelta(seconds=5)
    # How long a failed job waits at most before its second attempt. It doubles after
    # each further one.
    job_retry_delay: timedelta = timedelta(seconds=5)
    mail_from: EmailStr = "shop@example.com"
    # Where the store receives its orders.
    store_email: EmailStr = "orders@example.com"
    # Orders of one customer that the store has not decided about. Each of them keeps
    # pieces from everybody else. Load tests raise this limit.
    max_open_orders: PositiveInt = 3
    # How long the store may take to decide. After that, others can buy the pieces.
    order_lifetime: timedelta = timedelta(days=2)
    # Whoever knows this can log in as anybody. A fixed default would be public, in
    # this file. A random one is safe, but every restart logs everybody out.
    jwt_secret: Annotated[SecretStr, Field(min_length=32)] = Field(
        default_factory=lambda: SecretStr(secrets.token_urlsafe(32))
    )
    access_token_lifetime: timedelta = timedelta(minutes=15)
    # How long somebody stays logged in at most.
    refresh_token_lifetime: timedelta = timedelta(days=30)
    # Websites whose scripts may use this API from a browser. None by default.
    cors_origins: list[str] = []


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(get_settings)]
