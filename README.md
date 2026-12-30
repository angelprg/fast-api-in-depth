# FastAPI in depth: an e-commerce catalog, one pull request at a time

## Overview

This repository builds a product catalog API from an empty folder and explains every step. It is a tutorial first and a product second: the code is written the way a production project of this size would be, but clarity for the reader wins over speed and number of features.

The product is a small online store without a frontend. Customers will browse a catalog, fill a cart and place orders that reserve stock and reach the store by email. That is enough to run into the problems real services have, such as slow queries, race conditions, blocked event loops and lost background work.

You read the tutorial through its **pull requests**. Each one adds a single concept, and its description explains the theory, the code and the alternatives.

## What you will learn

- FastAPI and Pydantic v2, including how they work internally
- Async Python: the event loop, blocking calls, timeouts and cancellation
- SQLAlchemy 2.x and Alembic with PostgreSQL
- Advanced SQL: indexes, query plans, isolation levels and locking
- Authentication, roles and rate limiting
- Background jobs, retries, idempotency and the transactional outbox
- Domain-driven design, applied only where the business rules need it
- Caching, load testing, observability and safe deployments
- Modern Python tooling and syntax, meaning anything newer than Python 3.9

**You should already know** general programming, Python up to 3.9, HTTP, REST, JSON, basic SQL, Git and the basics of testing. These are used without explanation. Docker, Redis and job queues are explained from zero.

## How to follow the tutorial

Every step has a number, a branch and a pull request with the same content. Branches are never deleted, so you can always return to any step.

1. Open the first pull request in the [tutorial index](#tutorial-index) and read its **Goal** and **Concepts**.
2. Check out its branch to have the project exactly as it was at that step:

   ```bash
   git switch 01-project-setup
   ```

3. Follow the **Walkthrough** with the "Files changed" tab open. Reading the PR commit by commit also works, since the commits follow a logical order.
4. Run the commands in **Try it**, then answer the questions at the end.
5. Move on to the next number.

The pull requests of a topic are stacked: each one starts from the branch before it, so its diff shows only what that step adds.

[ROADMAP.md](ROADMAP.md) lists all the planned steps. The [design document](docs/fastapi-catalog-tutorial-design.md) records the decisions behind them.

## Architecture

The project is an installable Python package named `shop`, in `src/shop`. It runs as one process: Uvicorn, a web server, which passes each request to a FastAPI application. Products can be created, listed and read, and are kept in memory until the API restarts.

| Path | Purpose |
|---|---|
| `src/shop/main.py` | Builds the FastAPI application |
| `src/shop/health.py` | The health endpoint |
| `src/shop/config.py` | Settings, read from environment variables |
| `src/shop/errors.py` | Turns every error into the same response format |
| `src/shop/catalog/` | The catalog module: what the store sells |
| `examples/` | Small scripts that show one idea outside the product |
| `tests/` | The test suite, run with pytest |
| `.github/workflows/ci.yml` | The checks GitHub runs on every pull request |
| `Dockerfile` | Builds the image that runs the API |
| `pyproject.toml` | Project metadata, dependencies, and build and tool settings |
| `uv.lock` | The exact version of every dependency |
| `.python-version` | The Python version uv uses for this project |

## Getting started

You need Git and [uv](https://docs.astral.sh/uv/getting-started/installation/). If Python 3.14 is missing, uv downloads it.

```bash
git clone https://github.com/angelprg/fast-api-in-depth.git
```

```bash
cd fast-api-in-depth
```

Create the virtual environment and install the project into it:

```bash
uv sync
```

Start the API. `--reload` restarts it whenever a file changes:

```bash
uv run uvicorn --factory shop.main:create_app --reload
```

Open <http://127.0.0.1:8000/docs> for the interactive documentation, or call the API from another terminal:

```bash
curl http://127.0.0.1:8000/health
```

Run the tests:

```bash
uv run pytest
```

### Running in Docker

This needs [Docker](https://docs.docker.com/get-started/get-docker/) instead of uv. Build the image:

```bash
docker build --tag shop .
```

Start a container, and stop it with Ctrl+C:

```bash
docker run --rm --interactive --tty --publish 8000:8000 shop
```

### Changing the settings

Every setting has a default, so this is optional. Settings come from environment variables that start with `SHOP_`, or from a `.env` file:

```bash
cp .env.example .env
```

[`.env.example`](.env.example) lists and explains all of them. Restart the API after a change.

### Checking the code

Find likely bugs and outdated syntax:

```bash
uv run ruff check
```

Format the code:

```bash
uv run ruff format
```

Check the types:

```bash
uv run mypy
```

GitHub Actions runs the same checks and the tests on every pull request, and builds and starts the Docker image. The steps are in [`ci.yml`](.github/workflows/ci.yml).

## Tutorial index

### 1. Foundations

| Pull request | Branch | What it teaches |
|---|---|---|
| [01: Project setup with uv](https://github.com/angelprg/fast-api-in-depth/pull/1) | `01-project-setup` | Packages, virtual environments and lockfiles with uv and `pyproject.toml` |
| [02: Code quality with Ruff and mypy](https://github.com/angelprg/fast-api-in-depth/pull/2) | `02-code-quality` | What a linter, a formatter and a type checker each catch, and `X | Y` types |
| [03: The first endpoint](https://github.com/angelprg/fast-api-in-depth/pull/3) | `03-first-endpoint` | ASGI, and what FastAPI does between a request and your function |
| [04: Continuous integration with GitHub Actions](https://github.com/angelprg/fast-api-in-depth/pull/4) | `04-github-actions-ci` | Running lint, types and tests on a clean machine for every pull request |
| [05: Typed configuration](https://github.com/angelprg/fast-api-in-depth/pull/5) | `05-configuration` | Settings from environment variables, checked at startup, and the application factory |
| [06: A Docker image for the API](https://github.com/angelprg/fast-api-in-depth/pull/6) | `06-dockerfile` | Images, layers and the build cache, and testing the image in CI |

### 2. Core API

| Pull request | Branch | What it teaches |
|---|---|---|
| [07: Pydantic schemas](https://github.com/angelprg/fast-api-in-depth/pull/7) | `07-pydantic-schemas` | How Pydantic v2 validates and converts data, `Annotated` and the `type` statement |
| [08: Routing and parameters](https://github.com/angelprg/fast-api-in-depth/pull/8) | `08-routing-and-parameters` | How FastAPI fills function arguments from the path, the query string and the body |
| [09: Dependency injection](https://github.com/angelprg/fast-api-in-depth/pull/9) | `09-dependency-injection` | `Depends`, the dependency graph, and replacing dependencies in tests |
| [10: Error handling](https://github.com/angelprg/fast-api-in-depth/pull/10) | `10-error-handling` | Exception handlers, one error format, and keeping HTTP out of business errors |
| [11: Async primer](https://github.com/angelprg/fast-api-in-depth/pull/11) | `11-async-primer` | Coroutines, the event loop, and choosing between `def` and `async def` |

## License

[MIT](LICENSE)
