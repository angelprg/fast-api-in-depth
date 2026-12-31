from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from shop import health
from shop.cart.router import router as cart_router
from shop.catalog.page_cache import PageCache
from shop.catalog.router import category_router
from shop.catalog.router import router as product_router
from shop.config import Settings
from shop.database import create_engine, create_sessions
from shop.errors import PROBLEM_RESPONSES, add_error_handlers
from shop.inventory.router import router as stock_router
from shop.logs import configure_logging
from shop.media.public import FirstImages
from shop.media.router import router as image_router
from shop.media.storage import connect_storage
from shop.notifications.webhooks import documentation as webhook_documentation
from shop.orders.live import LiveUpdates
from shop.orders.router import router as order_router
from shop.request_log import RequestLog
from shop.shutdown import when_asked_to_stop
from shop.telemetry import start_telemetry, trace_queries
from shop.users.login_limit import LoginLimiter
from shop.users.router import auth_router
from shop.users.router import router as user_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application. Tests pass their own settings; the server passes none."""
    config = settings or Settings()
    if settings is None:
        # Only as a server. In tests, pytest collects the log.
        configure_logging(config)
        start_telemetry(config, "api")
    # Connects with the first command. The timeout keeps a login from waiting long if
    # Redis does not answer.
    redis = Redis.from_url(
        str(config.redis_url), socket_connect_timeout=1, socket_timeout=1
    )

    # Whoever has to wait for the cache does not need it, so it gets little time.
    cache_redis = Redis.from_url(
        str(config.cache_url), socket_connect_timeout=0.2, socket_timeout=0.2
    )

    # Runs once per process: up to `yield` before the first request, the rest at
    # shutdown.
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(config, "api")
        engines = [engine]
        app.state.sessions = create_sessions(engine)
        # The same connection pool, but with stricter transactions.
        app.state.serializable_sessions = create_sessions(
            engine.execution_options(isolation_level="SERIALIZABLE")
        )
        if config.replica_url:
            replica = create_engine(config, "api", config.replica_url)
            engines.append(replica)
            app.state.replica_sessions = create_sessions(replica)
        trace_queries(*engines)
        live_updates = LiveUpdates(redis)
        app.state.live_updates = live_updates
        async with (
            connect_storage(config) as image_storage,
            live_updates.listening(),
        ):
            app.state.image_storage = image_storage
            # The only place that knows both modules.
            app.state.product_images = FirstImages(image_storage)
            with when_asked_to_stop(live_updates.stop):
                yield
        await cache_redis.aclose()
        await redis.aclose()
        for each in engines:
            await each.dispose()

    app = FastAPI(
        # Requests that we send, and do not receive. Only for the documentation.
        webhooks=webhook_documentation,
        title=config.app_name,
        # Without a schema, FastAPI also leaves out /docs and /redoc.
        openapi_url="/openapi.json" if config.docs_enabled else None,
        responses=PROBLEM_RESPONSES,
        # Somebody asks for it every few seconds, and nobody wants to see that.
        telemetry={"exclude": lambda scope: scope["path"].startswith("/health")},
        # Checked before the body is read, and so before we know who is calling. Images
        # go directly to the storage, so 1 MB is plenty for everything else.
        max_body_size=1024 * 1024,
        lifespan=lifespan,
    )

    app.state.settings = config
    app.state.replica_sessions = None
    app.state.login_limiter = LoginLimiter(redis)
    app.state.page_cache = PageCache(cache_redis, config.product_cache_duration)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "If-Match", "Idempotency-Key"],
        # Scripts can only read a few headers of an answer, unless we name others.
        expose_headers=["ETag", "X-Request-ID"],
        # Browsers send no cookies along. Our tokens travel in a header instead.
        allow_credentials=False,
    )
    # Added last, so it is the outermost, and sees what all others answer.
    app.add_middleware(RequestLog)
    add_error_handlers(app)
    app.include_router(health.router)
    app.include_router(category_router)
    app.include_router(product_router)
    app.include_router(image_router)
    app.include_router(stock_router)
    app.include_router(cart_router)
    app.include_router(order_router)
    app.include_router(user_router)
    app.include_router(auth_router)

    return app
