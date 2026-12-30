from fastapi import FastAPI

from shop import health
from shop.catalog.router import router as catalog_router
from shop.catalog.store import ProductStore
from shop.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application. Tests pass their own settings; the server passes none."""
    settings = settings or Settings()

    app = FastAPI(
        title=settings.app_name,
        # Without a schema, FastAPI also leaves out /docs and /redoc.
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    # One store per application, so apps built by different tests share nothing.
    app.state.product_store = ProductStore()

    app.include_router(health.router)
    app.include_router(catalog_router)

    return app
