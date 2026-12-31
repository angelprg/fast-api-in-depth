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

### Rebuilding it by hand

Typing the project yourself teaches more than reading it. Every pull request has a **Build it by hand** section with all the commands of that step, in order, and a list of its commits with links to the files. The routine is the same each time:

1. Create the branch from the previous step.
2. Run the commands and write the files.
3. Run the checks, then commit in the listed order.
4. Push, and open a pull request against the previous branch.

When all the pull requests of a topic are ready, merge them in order. Point each one at `main` first, then merge it with a merge commit and keep the branch. For pull request number 2, for example:

```bash
gh pr edit 2 --base main
```

```bash
gh pr merge 2 --merge
```

Afterwards, update your local `main`:

```bash
git switch main && git pull
```

### More documents

[ROADMAP.md](ROADMAP.md) lists all the planned steps. The [design document](docs/fastapi-catalog-tutorial-design.md) records the decisions behind them.

## Architecture

The project is an installable Python package named `shop`, in `src/shop`. It is a modular monolith: one application, divided into modules that may only use the public parts of each other. It runs as four kinds of processes: the API answers requests, with several processes at a time if there is much to do, a worker does everything that can wait, a relay carries the news about orders from the database to the queue, and a scheduler puts jobs into the queue when their time has come. Docker Compose starts them together with PostgreSQL, Redis, RustFS, a storage for files, and Mailpit, a mail server for testing.

```mermaid
flowchart LR
    client([Client]) -->|HTTP| uvicorn

    subgraph api ["API processes (4 in Docker)"]
        uvicorn[Uvicorn] --> app[FastAPI application]
        app --> orders[orders module]
        orders -->|contents| cart
        orders -->|names and prices| catalog
        orders -->|reserve| inventory
        app --> cart[cart module]
        cart -->|names and prices| catalog
        cart -->|what is available?| inventory
        app --> catalog[catalog module]
        app --> media[media module]
        media -->|does the product exist?| catalog
        app --> inventory[inventory module]
        app --> users[users module]
        catalog -->|who is calling?| users
        inventory -->|who is calling?| users
    end

    subgraph worker [Worker process]
        jobs[Jobs] --> notifications[notifications module]
    end

    migrate[Migrations, run once at the start] --> postgres
    catalog --> postgres[(PostgreSQL)]
    orders --> postgres
    cart --> postgres
    notifications -->|email| mail[Mailpit]
    notifications -->|signed webhooks| store([System of the store])
    inventory --> postgres
    media --> postgres
    media -->|checks new images| storage[(RustFS)]
    client -->|uploads and loads images| storage
    users --> postgres
    users -->|login attempts| redis[(Redis)]
    catalog -->|finished pages| redis
    relay[Relay process] -->|new jobs, live updates| redis
    redis -->|live updates| orders
    postgres -->|saved events| relay
    redis -->|next job| jobs
    scheduler[Scheduler process] -->|jobs whose time has come| redis
    jobs -->|read the order| postgres
```

**Catalog.** Products belong to a category, and have variants, such as sizes, with a SKU and a price. The product list can be filtered by category and price, sorted, and read page by page. A full-text search finds products by their words. Everybody can look at the catalog, but only accounts with the staff role can change it.

**Product pages in a cache.** The API keeps finished product pages in Redis and reuses them for up to a minute. A change replaces the page at once. If Redis is down, all pages come from the database.

**Images.** The staff upload images of products. The files are in a storage that speaks the S3 protocol. Browsers send and load them directly, and the API only signs the permission to upload. The database remembers which images belong to which product.

**Inventory.** The staff record how many pieces of each variant there are. Everybody can ask how many are available.

**Cart.** Each customer has one cart. It shows current prices and warns when there are not enough pieces, but it does not reserve anything.

**Orders.** Placing an order copies the names and prices from the catalog, reserves the pieces and empties the cart, all in one transaction. An event is saved in the same transaction. The relay turns it into a job in a queue in Redis, and a worker process tells the store and the customer by email. Whichever part stops, nothing is lost. An order that the store does not answer within two days expires, and its pieces are free again. If a job fails, it is repeated, each time after a longer wait, and put aside after 10 attempts. A job may therefore run more than once, so a table remembers which emails were already sent. Mailpit catches the emails, and shows them at <http://127.0.0.1:8025>. The staff then confirm the order, which takes the pieces out of the warehouse, or cancel it, which makes them available again. A customer can have at most three orders that the store has not confirmed yet. Locks on the stock rows make sure that no piece is sold twice. The customer can keep a page open and sees the decision at once: the relay also announces each event through Redis, and the API processes pass it on as server-sent events. If the store has a system of its own, a worker also tells it about each event with a signed request, a webhook.

**A second database.** Optionally, visitors without a token search and browse on a replica: a second PostgreSQL server that repeats every change of the first one a moment later. `compose.replica.yaml` starts it, in the same way as the monitoring system. Whoever is logged in always asks the first one, and so sees their own changes.

**Monitoring.** All processes can send measurements to a monitoring system, such as the duration of requests and jobs, and how much work is waiting. They also record the way of each request through all processes as a trace. `compose.monitoring.yaml` starts one with a dashboard. It needs about 1 GB of disk space, so it is optional.

**Several processes.** No process keeps anything that others would need: accounts and orders are in PostgreSQL, counters, jobs and product pages are in Redis, and images are in the storage. So it does not matter which process answers a request. Each has its own pool of database connections. `compose.yaml` divides the 100 connections that PostgreSQL allows.

**Users.** People can register with an email address and a password, log in, stay logged in, and log out. Repeated attempts to log in are limited.

| Path | Purpose |
|---|---|
| `src/shop/main.py` | Builds the FastAPI application |
| `src/shop/shutdown.py` | Tells the application that the server is about to stop |
| `src/shop/health.py` | Tells others whether a process is alive, and whether it is ready for requests |
| `src/shop/jobs.py` | The job queue: what goes in, and what the workers do |
| `src/shop/logs.py`, `src/shop/request_log.py` | The log of all processes, with an id for each request |
| `src/shop/telemetry.py`, `src/shop/backlog.py` | Measurements of requests, jobs and waiting work, and traces |
| `src/shop/relay.py` | Carries events from the database to the queue and to the API processes |
| `src/shop/retries.py` | What happens to jobs that fail |
| `src/shop/retry_failed_jobs.py` | Gives the jobs that were put aside another chance |
| `src/shop/config.py` | Settings, read from environment variables |
| `src/shop/database.py` | The base of all models, and a database session per request |
| `src/shop/errors.py` | Turns every error into the same response format |
| `src/shop/pagination.py` | The format of a page of results |
| `src/shop/values.py` | Money and quantities, with their rules |
| `src/shop/catalog/` | The catalog module: what the store sells |
| `src/shop/inventory/` | The inventory module: how many pieces there are |
| `src/shop/media/` | The media module: images of products |
| `src/shop/create_bucket.py` | Prepares the storage for images, once |
| `src/shop/cart/` | The cart module: what a customer wants to buy |
| `src/shop/orders/` | The orders module: what a customer has bought |
| `src/shop/notifications/` | Tells the store and the customer about orders, by email |
| `src/shop/seed.py` | Fills the database with made-up products, for measurements |
| `src/shop/users/` | The users module: accounts and passwords |
| `src/shop/make_staff.py` | Gives an account the staff role |
| `src/shop/models.py` | Imports the models of all modules, for the migrations |
| `migrations/` | One script for each change to the tables. They give up quickly when a table is busy, and try again |
| `examples/` | Small scripts that show one idea outside the product |
| `load_tests/` | Simulated customers, for measurements with Locust |
| `tests/` | The test suite, run with pytest |
| `.github/workflows/ci.yml` | The checks GitHub runs on every pull request |
| `Dockerfile` | Builds the image that runs all of our processes, in two stages and without root |
| `compose.yaml` | Starts the API, the worker, the relay, the scheduler, PostgreSQL, Redis, the storage and a mail server together |
| `compose.monitoring.yaml`, `monitoring/` | An optional monitoring system with a dashboard |
| `compose.replica.yaml`, `replica/` | An optional second database server that follows the first one |
| `pyproject.toml` | Project metadata, dependencies, and build and tool settings |
| `uv.lock` | The exact version of every dependency |
| `.python-version` | The Python version uv uses for this project |

## Getting started

You need Git, [Docker](https://docs.docker.com/get-started/get-docker/) and [uv](https://docs.astral.sh/uv/getting-started/installation/). If Python 3.14 is missing, uv downloads it.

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

Start PostgreSQL, Redis, the storage for images and a mail server for testing, and create the tables:

```bash
docker compose up --detach --wait db redis mail storage
```

```bash
uv run alembic upgrade head
```

Prepare the storage for images:

```bash
uv run python -m shop.create_bucket
```

Start the API. `--reload` restarts it whenever a file changes:

```bash
uv run uvicorn --factory shop.main:create_app --reload
```

Everything that happens after a request needs three more processes, each in a terminal of its own. Without them, orders work, but nobody receives an email until they run. The relay carries events from the database to the queue:

```bash
uv run python -m shop.relay
```

The worker does the jobs:

```bash
uv run taskiq worker shop.jobs:create_broker --workers 1 --max-async-tasks 7
```

The scheduler repeats jobs that have failed, and starts those with a timetable. Only one may run at a time:

```bash
uv run taskiq scheduler shop.jobs:create_scheduler --update-interval 5
```

Open <http://127.0.0.1:8000/docs> for the interactive documentation, or call the API from another terminal:

```bash
curl http://127.0.0.1:8000/health
```

Run the tests. They need PostgreSQL, Redis and the storage to be running, and use places of their own: the database `shop_test` in PostgreSQL, number 1 in Redis, and the bucket `images-test`:

```bash
uv run pytest
```

### Running in Docker

This needs only Docker, not uv. Build the image, start PostgreSQL, Redis, the storage and the mail server, run the migrations and start all processes of the application:

```bash
docker compose up --build --detach --wait
```

The API answers on <http://127.0.0.1:8000>. The code is part of the image. To build it again after each change, leave this running:

```bash
docker compose watch
```

Stop everything, and keep the data:

```bash
docker compose down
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

Check which module imports which, against the rules in `pyproject.toml`:

```bash
uv run lint-imports
```

GitHub Actions runs the same checks and the tests on every pull request, and starts the Compose services. The steps are in [`ci.yml`](.github/workflows/ci.yml).

### Measuring under load

[Locust](https://locust.io) simulates many customers at the same time. `load_tests/customers.py` defines three kinds: a `Visitor` asks for the same page again and again, a `Shopper` looks around, searches and opens products, and a `Buyer` places orders. Buyers need a variant with plenty of stock, whose id is in the variable `VARIANT`, and an API that was started with `SHOP_MAX_OPEN_ORDERS=1000000`. This simulates 20 visitors for 15 seconds:

```bash
uv run locust --locustfile load_tests/customers.py --headless --users 20 --spawn-rate 50 --run-time 15s --host http://127.0.0.1:8000 --only-summary Visitor
```

To see where the time goes, start the same with more users and `Shopper` instead of `Visitor`. While it runs, let [py-spy](https://github.com/benfred/py-spy) watch the API from a second container for 10 seconds. The result is `profile.svg`, which you can open in a browser:

```bash
docker run --rm --pid container:fast-api-in-depth-api-1 --cap-add SYS_PTRACE --volume "$PWD":/out ghcr.io/astral-sh/uv:0.14.0-python3.14-trixie-slim uvx py-spy@0.4.4 record --pid 1 --duration 10 --output /out/profile.svg
```

Only measure your own server.

### Change the catalog

Only the staff may add products. Register an account at http://127.0.0.1:8000/docs, and give it the staff role:

```bash
uv run python -m shop.make_staff ana@example.com
```

Then use the "Authorize" button on the same page. The user name is the email address.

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
| [12: Docker Compose and PostgreSQL](https://github.com/angelprg/fast-api-in-depth/pull/12) | `12-compose-postgres` | Services, volumes and health checks, and why started is not the same as ready |
| [13: The database session](https://github.com/angelprg/fast-api-in-depth/pull/13) | `13-database-session` | Engine, connection pool, session and unit of work, and the application lifespan |
| [14: Testing with a real database](https://github.com/angelprg/fast-api-in-depth/pull/14) | `14-database-tests` | Isolated, fast tests with transactions and savepoints, and async fixtures |
| [15: The first model](https://github.com/angelprg/fast-api-in-depth/pull/15) | `15-first-model` | SQLAlchemy 2 typed models, flushes, the identity map, and UUIDv7 keys |
| [16: Migrations with Alembic](https://github.com/angelprg/fast-api-in-depth/pull/16) | `16-alembic-migrations` | Versioned changes to the tables, reviewing generated migrations, and detecting drift |
| [17: Product CRUD](https://github.com/angelprg/fast-api-in-depth/pull/17) | `17-product-crud` | Router, service and model layers, flush and commit, and partial updates |

### 3. Catalog

| Pull request | Branch | What it teaches |
|---|---|---|
| [18: Categories](https://github.com/angelprg/fast-api-in-depth/pull/18) | `18-categories` | Foreign keys, relationships, and why lazy loading needs await |
| [19: Product variants](https://github.com/angelprg/fast-api-in-depth/pull/19) | `19-product-variants` | Ownership with cascades, exact prices, and check constraints |
| [20: The N+1 problem](https://github.com/angelprg/fast-api-in-depth/pull/20) | `20-n-plus-one-problem` | **Problem:** a listing that sends more queries the longer it gets |
| [21: Loading strategies](https://github.com/angelprg/fast-api-in-depth/pull/21) | `21-loading-strategies` | `joinedload`, `selectinload`, and making lazy loading an error |
| [22: Filtering and sorting](https://github.com/angelprg/fast-api-in-depth/pull/22) | `22-filtering-and-sorting` | Composable queries, query parameter models, and safe sorting |
| [23: Offset pagination](https://github.com/angelprg/fast-api-in-depth/pull/23) | `23-offset-pagination` | `LIMIT` and `OFFSET`, generic types, and their two weaknesses |
| [24: Reading query plans](https://github.com/angelprg/fast-api-in-depth/pull/24) | `24-slow-queries` | **Problem:** `EXPLAIN ANALYZE` on 200,000 products, before any index exists |
| [25: Indexes](https://github.com/angelprg/fast-api-in-depth/pull/25) | `25-indexes` | B-tree and composite indexes, what they cost, and why one was ignored |
| [26: Cursor pagination](https://github.com/angelprg/fast-api-in-depth/pull/26) | `26-cursor-pagination` | Pages that stay fast and stable, row comparison, and generic functions |
| [27: Search with `ILIKE`](https://github.com/angelprg/fast-api-in-depth/pull/27) | `27-search-with-ilike` | **Problem:** pattern search reads the whole table and does not understand words |
| [28: Full-text search](https://github.com/angelprg/fast-api-in-depth/pull/28) | `28-full-text-search` | `tsvector`, ranking, GIN indexes and generated columns |

### 4. Security

| Pull request | Branch | What it teaches |
|---|---|---|
| [29: Users and passwords](https://github.com/angelprg/fast-api-in-depth/pull/29) | `29-users-and-passwords` | Password hashing with Argon2, salts, and secrets that stay secret |
| [30: Module boundaries](https://github.com/angelprg/fast-api-in-depth/pull/30) | `30-module-boundaries` | A modular monolith, public interfaces, and import rules checked in CI |
| [31: JWT authentication](https://github.com/angelprg/fast-api-in-depth/pull/31) | `31-jwt-authentication` | Signed tokens, the OAuth2 password flow, and a current-user dependency |
| [32: Refresh token rotation](https://github.com/angelprg/fast-api-in-depth/pull/32) | `32-refresh-token-rotation` | Long sessions that can be revoked, detecting stolen tokens, and a first row lock |
| [33: Roles and permissions](https://github.com/angelprg/fast-api-in-depth/pull/33) | `33-roles-and-permissions` | Authorization as a dependency, 401 against 403, and a test that finds unprotected endpoints |
| [34: CORS](https://github.com/angelprg/fast-api-in-depth/pull/34) | `34-cors` | What browsers enforce, what they don't, and preflight requests |
| [35: Limiting login attempts](https://github.com/angelprg/fast-api-in-depth/pull/35) | `35-login-brute-force` | **Problem:** a limit kept in memory fails with more than one process |
| [36: Rate limiting with Redis](https://github.com/angelprg/fast-api-in-depth/pull/36) | `36-redis-rate-limiting` | Redis basics, atomic counters, and what to do when a helper fails |

### 5. Cart and orders

| Pull request | Branch | What it teaches |
|---|---|---|
| [37: The inventory module](https://github.com/angelprg/fast-api-in-depth/pull/37) | `37-inventory-stock` | A second business module, its public interface, and why stock is not a column of the catalog |
| [38: The cart](https://github.com/angelprg/fast-api-in-depth/pull/38) | `38-cart` | Upserts with `ON CONFLICT`, composite keys, and combining modules without extra queries |
| [39: Placing an order](https://github.com/angelprg/fast-api-in-depth/pull/39) | `39-place-order` | One transaction across several modules, copies on purpose, and who owns an order |
| [40: The life of an order](https://github.com/angelprg/fast-api-in-depth/pull/40) | `40-order-lifecycle` | A small state machine, and what each change does to the stock |
| [41: Telling the store by email](https://github.com/angelprg/fast-api-in-depth/pull/41) | `41-order-email` | Ports and adapters with `Protocol`, and what to do first: send or commit |

### 6. Async in depth

| Pull request | Branch | What it teaches |
|---|---|---|
| [42: Blocking the event loop](https://github.com/angelprg/fast-api-in-depth/pull/42) | `42-blocking-the-event-loop` | **Problem:** one blocking call stops every request. Load tests with Locust, and percentiles |
| [43: Waiting without blocking](https://github.com/angelprg/fast-api-in-depth/pull/43) | `43-non-blocking-email` | Async clients against threads, measured, and when to use which |
| [44: Doing two things at once](https://github.com/angelprg/fast-api-in-depth/pull/44) | `44-concurrent-io` | Structured concurrency with `TaskGroup`, exception groups and `except*` |
| [45: Timeouts and cancellation](https://github.com/angelprg/fast-api-in-depth/pull/45) | `45-timeouts-and-cancellation` | Time limits, how `CancelledError` works, and what happens when a customer leaves |
| [46: Running out of connections](https://github.com/angelprg/fast-api-in-depth/pull/46) | `46-pool-exhaustion` | **Problem:** an open transaction keeps its connection while the code waits for something else |
| [47: Connection pools and short transactions](https://github.com/angelprg/fast-api-in-depth/pull/47) | `47-connection-pools` | Releasing connections early, and why a larger pool can be slower |

### 7. Consistency

| Pull request | Branch | What it teaches |
|---|---|---|
| [48: Selling the same piece twice](https://github.com/angelprg/fast-api-in-depth/pull/48) | `48-overselling` | **Problem:** a race under `READ COMMITTED`, reproduced reliably |
| [49: Pessimistic locking](https://github.com/angelprg/fast-api-in-depth/pull/49) | `49-pessimistic-locking` | `SELECT ... FOR UPDATE`, deadlocks, and locking in a fixed order |
| [50: The lost update](https://github.com/angelprg/fast-api-in-depth/pull/50) | `50-lost-update` | **Problem:** the second save overwrites the first, and no lock can help |
| [51: Optimistic locking](https://github.com/angelprg/fast-api-in-depth/pull/51) | `51-optimistic-locking` | Version numbers, `ETag` and `If-Match`, and how SQLAlchemy checks them |
| [52: Write skew](https://github.com/angelprg/fast-api-in-depth/pull/52) | `52-write-skew` | **Problem:** two correct transactions that break a rule together |
| [53: Serializable transactions](https://github.com/angelprg/fast-api-in-depth/pull/53) | `53-serializable-isolation` | Isolation levels, repeating refused transactions, and what that costs |
| [54: Did my order arrive?](https://github.com/angelprg/fast-api-in-depth/pull/54) | `54-duplicate-checkout` | **Problem:** a lost answer, and why neither repeating nor waiting is right |
| [55: Idempotency keys](https://github.com/angelprg/fast-api-in-depth/pull/55) | `55-idempotency-keys` | Making `POST` safe to repeat, and why the key and the effect share a transaction |

### 8. Domain-driven design

| Pull request | Branch | What it teaches |
|---|---|---|
| [56: Value objects](https://github.com/angelprg/fast-api-in-depth/pull/56) | `56-value-objects` | `Money` and `Quantity` instead of `int`, in Python and in the database |
| [57: Aggregates](https://github.com/angelprg/fast-api-in-depth/pull/57) | `57-aggregates` | Moving rules from functions into the objects they protect |
| [58: Repositories and a unit of work](https://github.com/angelprg/fast-api-in-depth/pull/58) | `58-repositories-and-unit-of-work` | Separating rules from queries, and when that is not worth it |
| [59: Domain events](https://github.com/angelprg/fast-api-in-depth/pull/59) | `59-domain-events` | Recording what happened, and reacting only after the commit |

### 9. Background work

| Pull request | Branch | What it teaches |
|---|---|---|
| [60: Background tasks](https://github.com/angelprg/fast-api-in-depth/pull/60) | `60-background-tasks` | `BackgroundTasks`: what they do, and what they do not do |
| [61: A crash loses the emails](https://github.com/angelprg/fast-api-in-depth/pull/61) | `61-lost-background-tasks` | **Problem:** background tasks live in memory. Tests that kill a process |
| [62: A job queue](https://github.com/angelprg/fast-api-in-depth/pull/62) | `62-job-queue` | Queues, workers and acknowledgement. The options compared, and why Taskiq |
| [63: Retries](https://github.com/angelprg/fast-api-in-depth/pull/63) | `63-job-retries` | Exponential backoff, jitter, and a place for jobs that failed |
| [64: Idempotent jobs](https://github.com/angelprg/fast-api-in-depth/pull/64) | `64-idempotent-jobs` | Why jobs run at least once, and how a repeated job sends one email |
| [65: One action, two systems](https://github.com/angelprg/fast-api-in-depth/pull/65) | `65-dual-write` | **Problem:** the order is saved, but its job never reaches the queue |
| [66: The transactional outbox](https://github.com/angelprg/fast-api-in-depth/pull/66) | `66-transactional-outbox` | Order and event in one transaction, a relay, and `SKIP LOCKED` |
| [67: Scheduled jobs](https://github.com/angelprg/fast-api-in-depth/pull/67) | `67-scheduled-jobs` | Cron, a partial index, and orders that expire while the store confirms them |

### 10. Files and real time

| Pull request | Branch | What it teaches |
|---|---|---|
| [68: Image uploads](https://github.com/angelprg/fast-api-in-depth/pull/68) | `68-image-uploads` | `UploadFile`, object storage, and why the body is read before the token is checked |
| [69: Presigned uploads](https://github.com/angelprg/fast-api-in-depth/pull/69) | `69-presigned-urls` | The API signs a permission, and the browser sends the file to the storage |
| [70: Streaming export](https://github.com/angelprg/fast-api-in-depth/pull/70) | `70-streaming-export` | Generators, server-side cursors, and who closes the session when a client hangs up |
| [71: Live order updates](https://github.com/angelprg/fast-api-in-depth/pull/71) | `71-order-events` | Server-sent events, publish/subscribe in Redis, and one subscription for all customers |
| [72: Webhooks](https://github.com/angelprg/fast-api-in-depth/pull/72) | `72-webhooks` | Signed requests to other systems, thin messages, and the receiver's side |

### 11. Observability

| Pull request | Branch | What it teaches |
|---|---|---|
| [73: Structured logging](https://github.com/angelprg/fast-api-in-depth/pull/73) | `73-structured-logging` | Context variables, a pure ASGI middleware, and one id from the request to its jobs |
| [74: Metrics](https://github.com/angelprg/fast-api-in-depth/pull/74) | `74-metrics` | Counters, gauges and histograms with OpenTelemetry, and a dashboard in Grafana |
| [75: Tracing](https://github.com/angelprg/fast-api-in-depth/pull/75) | `75-tracing` | Spans, and how the context travels from the request through outbox and queue to the job |

### 12. Scalability

| Pull request | Branch | What it teaches |
|---|---|---|
| [76: Load test and profile](https://github.com/angelprg/fast-api-in-depth/pull/76) | `76-load-test-and-profile` | Throughput, percentiles and flame graphs, and a connection pool that was not one |
| [77: Caching](https://github.com/angelprg/fast-api-in-depth/pull/77) | `77-caching` | **Problem:** cached product pages are fast, but do not notice changes |
| [78: Cache invalidation](https://github.com/angelprg/fast-api-in-depth/pull/78) | `78-cache-invalidation` | Notes after the commit, versions against slow readers, and one load for a whole crowd |
| [79: Multiple workers](https://github.com/angelprg/fast-api-in-depth/pull/79) | `79-multiple-workers` | Stateless processes, a key that all of them share, and dividing the database connections |
| [80: Read replicas](https://github.com/angelprg/fast-api-in-depth/pull/80) | `80-read-replicas` | Streaming replication, lag, and seeing your own changes |

### 13. Production readiness

| Pull request | Branch | What it teaches |
|---|---|---|
| [81: Health checks](https://github.com/angelprg/fast-api-in-depth/pull/81) | `81-health-checks` | Alive or ready: two questions, two reactions, and why the first one must not ask the database |
| [82: Graceful shutdown](https://github.com/angelprg/fast-api-in-depth/pull/82) | `82-graceful-shutdown` | Signals, time limits that fit together, and streams that know when to end |
| [83: Migration locks](https://github.com/angelprg/fast-api-in-depth/pull/83) | `83-migration-locks` | **Problem:** a change of less than a millisecond stops the shop for seconds |
| [84: Zero-downtime migrations](https://github.com/angelprg/fast-api-in-depth/pull/84) | `84-zero-downtime-migrations` | Expand and contract, lock timeouts, filling in portions, and renaming a column in an open shop |
| [85: A production image](https://github.com/angelprg/fast-api-in-depth/pull/85) | `85-production-image` | Two stages, no root, compiled in advance, and why the image did not get smaller |

### 14. For the storefront

| Pull request | Branch | What it teaches |
|---|---|---|
| [86: Products by slug](https://github.com/angelprg/fast-api-in-depth/pull/86) | `86-product-by-slug` | An address for people next to the one for programs |
| [87: Images in lists](https://github.com/angelprg/fast-api-in-depth/pull/87) | `87-images-in-lists` | How a module uses another one without importing it |
| [88: Trusted client address](https://github.com/angelprg/fast-api-in-depth/pull/88) | `88-trusted-client-address` | Why a header is only a claim, and whom to believe |

## License

[MIT](LICENSE)
