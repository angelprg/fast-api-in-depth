from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from shop import health
from shop.catalog.router import router as catalog_router
from shop.catalog.store import ProductStore
from shop.config import Settings
from shop.errors import PROBLEM_RESPONSES, add_error_handlers


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application. Tests pass their own settings; the server passes none."""
    config = settings or Settings()

    # Runs once per process: up to `yield` before the first request, the rest at
    # shutdown.
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_async_engine(str(config.database_url))
        # By default, objects forget their values on commit and load them again when
        # used. That hidden query does not work in async code, so it is turned off.
        app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
        yield
        await engine.dispose()

    app = FastAPI(
        title=config.app_name,
        # Without a schema, FastAPI also leaves out /docs and /redoc.
        openapi_url="/openapi.json" if config.docs_enabled else None,
        responses=PROBLEM_RESPONSES,
        lifespan=lifespan,
    )
    # One store per application, so apps built by different tests share nothing.
    app.state.product_store = ProductStore()

    add_error_handlers(app)
    app.include_router(health.router)
    app.include_router(catalog_router)

    return app
