from pydantic import PostgresDsn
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
