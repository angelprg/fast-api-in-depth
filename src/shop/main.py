from fastapi import FastAPI

from shop.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application. Tests pass their own settings; the server passes none."""
    settings = settings or Settings()

    app = FastAPI(
        title=settings.app_name,
        # Without a schema, FastAPI also leaves out /docs and /redoc.
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )

    # FastAPI runs a plain `def` endpoint in a worker thread. Step 11 explains when
    # to write `async def` instead.
    @app.get("/health")
    def read_health() -> dict[str, str]:
        """Report that the process is running and can answer requests."""
        return {"status": "ok"}

    return app
