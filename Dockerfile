FROM python:3.14-slim-trixie

# Take the uv program from its official image instead of installing it with pip.
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/

# Leave out mypy, pytest and the other development tools.
ENV UV_NO_DEV=1
# Use the Python of the base image, and fail rather than download another one.
ENV UV_PYTHON_DOWNLOADS=never
# The download cache below is on another file system, so files cannot be hard-linked.
ENV UV_LINK_MODE=copy

WORKDIR /app

# Dependencies change rarely and take the longest, so they get their own layer. It is
# rebuilt only when one of these two files changes.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project

# The code changes all the time, so it comes last.
COPY migrations ./migrations
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked

# Lets the CMD below find uvicorn without `uv run`.
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

# 0.0.0.0 accepts connections from outside the container; the default, 127.0.0.1,
# would only accept them from inside it.
# When asked to stop, Uvicorn finishes the requests that are running, but waits at most
# this long. A download over a bad connection could take hours.
CMD ["uvicorn", "--factory", "shop.main:create_app", "--host", "0.0.0.0", "--port", "8000", \
     "--timeout-graceful-shutdown", "5"]
