# There are two stages. This one has all the tools, and is thrown away in the end.
FROM python:3.14-slim-trixie AS build

# Take the uv program from its official image instead of installing it with pip.
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/

# Leave out mypy, pytest and the other development tools.
ENV UV_NO_DEV=1
# Use the Python of the base image, and fail rather than download another one.
ENV UV_PYTHON_DOWNLOADS=never
# The download cache below is on another file system, so files cannot be hard-linked.
ENV UV_LINK_MODE=copy
# Python translates each file before it runs it, and normally keeps the result for the
# next time. A container has no next time, so do it once and for all here.
ENV UV_COMPILE_BYTECODE=1

WORKDIR /app

# Dependencies change rarely and take the longest, so they get their own layer. It is
# rebuilt only when one of these two files changes.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project

# The code changes all the time, so it comes last. By default, uv only installs a link
# to ./src. With --no-editable it copies the code into .venv, which is then complete.
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-editable


# The second stage starts again from the empty base image. This is what we run.
FROM python:3.14-slim-trixie

# Whoever breaks into the application gets only the rights of this user. A fixed number
# makes it recognizable outside of the container.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin shop

WORKDIR /app

# Everything still belongs to root. So the application can read its own code, but not
# change it.
COPY pyproject.toml ./
COPY migrations ./migrations
COPY --from=build /app/.venv ./.venv

# Lets the CMD below find uvicorn without `uv run`.
ENV PATH="/app/.venv/bin:$PATH"

USER shop

EXPOSE 8000

# 0.0.0.0 accepts connections from outside the container; the default, 127.0.0.1,
# would only accept them from inside it.
# When asked to stop, Uvicorn finishes the requests that are running, but waits at most
# this long. A download over a bad connection could take hours.
CMD ["uvicorn", "--factory", "shop.main:create_app", "--host", "0.0.0.0", "--port", "8000", \
     "--timeout-graceful-shutdown", "5"]
