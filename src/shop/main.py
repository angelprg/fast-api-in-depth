from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from shop import health
from shop.cart.router import router as cart_router
from shop.catalog.router import category_router
from shop.catalog.router import router as product_router
from shop.config import Settings
from shop.errors import PROBLEM_RESPONSES, add_error_handlers
from shop.inventory.router import router as stock_router
from shop.notifications.email import EmailMessenger
from shop.orders.ports import OrderMessenger
from shop.orders.router import router as order_router
from shop.users.login_limit import LoginLimiter
from shop.users.router import auth_router
from shop.users.router import router as user_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application. Tests pass their own settings; the server passes none."""
    config = settings or Settings()
    # Connects with the first command. The timeout keeps a login from waiting long if
    # Redis does not answer.
    redis = Redis.from_url(
        str(config.redis_url), socket_connect_timeout=1, socket_timeout=1
    )

    # Runs once per process: up to `yield` before the first request, the rest at
    # shutdown.
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_async_engine(
            str(config.database_url),
            pool_size=config.database_pool_size,
            max_overflow=config.database_max_overflow,
            pool_timeout=config.database_pool_timeout.total_seconds(),
        )
        # By default, objects forget their values on commit and load them again when
        # used. That hidden query does not work in async code, so it is turned off.
        app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
        # The same connection pool, but with stricter transactions.
        app.state.serializable_sessions = async_sessionmaker(
            engine.execution_options(isolation_level="SERIALIZABLE"),
            expire_on_commit=False,
        )
        yield
        await redis.aclose()
        await engine.dispose()

    app = FastAPI(
        title=config.app_name,
        # Without a schema, FastAPI also leaves out /docs and /redoc.
        openapi_url="/openapi.json" if config.docs_enabled else None,
        responses=PROBLEM_RESPONSES,
        lifespan=lifespan,
    )

    app.state.settings = config
    app.state.login_limiter = LoginLimiter(redis)
    # `app.state` accepts anything. The annotation is what makes mypy compare the
    # adapter with its port.
    messenger: OrderMessenger = EmailMessenger(config)
    app.state.order_messenger = messenger

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "If-Match", "Idempotency-Key"],
        # Scripts can only read a few headers of an answer, unless we name others.
        expose_headers=["ETag"],
        # Browsers send no cookies along. Our tokens travel in a header instead.
        allow_credentials=False,
    )
    add_error_handlers(app)
    app.include_router(health.router)
    app.include_router(category_router)
    app.include_router(product_router)
    app.include_router(stock_router)
    app.include_router(cart_router)
    app.include_router(order_router)
    app.include_router(user_router)
    app.include_router(auth_router)

    return app
