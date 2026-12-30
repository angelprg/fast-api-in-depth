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
