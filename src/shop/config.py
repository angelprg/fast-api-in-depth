import base64
import secrets
from datetime import timedelta
from typing import Annotated, Literal, Self

from fastapi import Depends, Request
from pydantic import (
    AfterValidator,
    EmailStr,
    Field,
    HttpUrl,
    PositiveInt,
    PostgresDsn,
    RedisDsn,
    SecretStr,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


def check_webhook_secret(secret: SecretStr) -> SecretStr:
    """Find mistakes at startup, and not when the first message has to be signed."""
    prefix, _, key = secret.get_secret_value().partition("_")
    # `validate` refuses characters that do not belong to base64, instead of skipping.
    if prefix != "whsec" or len(base64.b64decode(key, validate=True)) < 24:
        raise ValueError("must be `whsec_` and at least 24 random bytes in base64")
    return secret


class Settings(BaseSettings):
    """Everything that may differ between environments, read once at startup.

    Each field is filled from, in order: an argument, an environment variable such as
    `SHOP_DOCS_ENABLED`, the `.env` file, and finally the default below.
    """

    # frozen: nothing can change a setting while the application is running.
    model_config = SettingsConfigDict(env_prefix="SHOP_", env_file=".env", frozen=True)

    app_name: str = "Shop API"
    docs_enabled: bool = True
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Text for people, JSON for programs that collect logs.
    log_format: Literal["text", "json"] = "text"
    # Where to send measurements, such as http://127.0.0.1:4318. Nowhere by default.
    otlp_url: HttpUrl | None = None
    metrics_interval: timedelta = timedelta(seconds=15)
    # The share of requests whose trace is recorded: 0.1 is every tenth.
    trace_ratio: Annotated[float, Field(ge=0, le=1)] = 1
    # `postgresql` is the database, and `asyncpg` the driver SQLAlchemy talks through.
    database_url: PostgresDsn = PostgresDsn(
        "postgresql+asyncpg://shop:shop@127.0.0.1:5432/shop"
    )
    # A copy of the database that may only be read, and is always a little behind.
    replica_url: PostgresDsn | None = None
    # Connections that stay open once they were needed, for each process. PostgreSQL
    # allows 100 in total by default.
    database_pool_size: Annotated[int, Field(ge=1)] = 15
    # How many more there may be at busy times. These are closed after each use, and a
    # new connection costs more than most of our queries.
    database_max_overflow: Annotated[int, Field(ge=0)] = 0
    # How long a request waits for a free connection.
    database_pool_timeout: timedelta = timedelta(seconds=5)
    # The number at the end selects one of the separate databases inside Redis.
    redis_url: RedisDsn = RedisDsn("redis://127.0.0.1:6379/0")
    # Everything in there may be deleted at any time, so it has a database of its own.
    cache_url: RedisDsn = RedisDsn("redis://127.0.0.1:6379/2")
    # How long a product page is reused, if the product does not change. 0 turns it off.
    product_cache_duration: timedelta = timedelta(minutes=1)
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
    # A system of the store that wants to hear about orders. Without an address, nothing
    # is sent. The secret starts with `whsec_`, and both sides have to know it.
    webhook_url: HttpUrl | None = None
    webhook_secret: (
        Annotated[SecretStr, AfterValidator(check_webhook_secret)] | None
    ) = None
    # Much shorter than a job may take, and long enough for a slow receiver.
    webhook_timeout: timedelta = timedelta(seconds=10)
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
    # Our website sends this with the address of its visitor. Whoever knows it can claim
    # any address, and so avoid the login limit. Without it, we believe nobody.
    storefront_secret: Annotated[SecretStr, Field(min_length=32)] | None = None
    # How many API processes there are. Uvicorn reads the same variable, so this one has
    # no prefix.
    web_concurrency: PositiveInt = Field(1, validation_alias="WEB_CONCURRENCY")
    access_token_lifetime: timedelta = timedelta(minutes=15)
    # How long somebody stays logged in at most.
    refresh_token_lifetime: timedelta = timedelta(days=30)
    # Websites whose scripts may use this API from a browser. None by default.
    cors_origins: list[str] = []

    @model_validator(mode="after")
    def processes_share_one_secret(self) -> Self:
        # `model_fields_set` contains what was given, and not what is a default.
        if self.web_concurrency > 1 and "jwt_secret" not in self.model_fields_set:
            raise ValueError(
                "jwt_secret is required with several processes, because each would"
                " otherwise invent its own and reject the logins of the others"
            )
        return self

    @model_validator(mode="after")
    def webhooks_need_a_secret(self) -> Self:
        if self.webhook_url and not self.webhook_secret:
            raise ValueError("SHOP_WEBHOOK_URL needs SHOP_WEBHOOK_SECRET as well")
        return self


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(get_settings)]
