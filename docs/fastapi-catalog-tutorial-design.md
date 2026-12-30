# FastAPI e-commerce catalog as a PR-by-PR tutorial: design

This repository will build a product catalog API from scratch and teach FastAPI in depth along the way. The README is the entry point, and the tutorial is then read in order through the pull requests. The product is a modular monolith in which a customer browses a catalog, fills a cart and places an order that reserves stock and is emailed to the store. There are no payments. The plan has 85 steps in 13 topics, and the [roadmap](../ROADMAP.md) lists every one. This document records the decisions behind the plan, as approved on 29 December 2026.

## Terms

- **Step**: One pull request of the tutorial: one main concept, one branch, one row in the roadmap. Avoid: lesson, chapter.
- **Topic**: One of the 13 groups that steps belong to, such as Foundations or Consistency. Avoid: section, phase.
- **Module**: A Python package that implements one bounded context (its tables, logic and routes) and exposes a small public interface to the others. Avoid: service, app.
- **Bounded context**: DDD term for an area of the business where each word has one precise meaning; a product in the catalog and a line in an order are different things. Avoid: domain, layer.
- **Aggregate**: DDD term for a group of objects changed together through one root object, which protects their rules within a single transaction. Avoid: entity group.
- **Port**: A small interface, written as a Python `Protocol`, that a module defines for something outside it, such as sending an order message or storing an image. Avoid: gateway, driver.
- **Domain event**: A record that something meaningful happened in the business, such as an order being placed, stated in the past tense. Avoid: message, signal.
- **MVP**: The first complete version of the product: browse the catalog, fill a cart, place an order against available stock, and have that order emailed to the store. There is no payment anywhere in the project. Avoid: prototype, demo.
- **Unit of work**: The set of changes that are saved together or not at all. In SQLAlchemy the session plays this role; the DDD modules wrap it in a small class. Avoid: transaction manager.
- **Reservation**: Stock set aside for a placed order, so that nobody else can buy it, until the order is confirmed, cancelled or expired. Avoid: hold, lock.

## Why

The goal, in the words of the brief: "Build a product catalog API from scratch in a repository that works as an in-depth FastAPI tutorial." Also from the brief: "Clarity for the reader takes priority over speed and feature count."

The reader is assumed to know general programming, Python up to 3.9, HTTP, REST, JSON, basic SQL, Git and basic testing. Everything newer or deeper is explained the first time it appears: modern Python syntax and tooling, how FastAPI and Pydantic work internally, async, SQLAlchemy 2.x and Alembic, advanced SQL, Docker, Redis and job queues.

## Roadmap

The approved steps are in [ROADMAP.md](../ROADMAP.md), which is the only copy and is kept up to date.

**Length.** The answer on length was about 75 steps, and the plan came out at 85. The difference comes from keeping each problem and its fix in separate PRs. The 85-step plan was approved on 29 December 2026.

## Architecture

One codebase in a `src/` layout, with one package per bounded context:

| Module | Owns | Added in |
|---|---|---|
| `catalog` | Categories, products, variants, prices, search | Steps 07 to 28 |
| `users` | Accounts, passwords, tokens, roles | Step 29 |
| `inventory` | Stock per variant, reservations | Step 37 |
| `cart` | The customer's current selection | Step 38 |
| `orders` | Orders, their states, idempotency keys | Step 39 |
| `notifications` | Order emails, later webhooks | Step 41 |
| `media` | Product images | Step 68 |

Shared technical code, such as settings, the database engine, error handling and the outbox, lives in one small package that contains no business rules. Modules call each other only through their public interfaces, and import-linter checks this in CI from step 30.

**Processes.** The API runs from step 03, the job worker from step 62 and the scheduler from step 67, all from the same codebase and image.

**Compose services, each added only when a step needs it.** PostgreSQL (12), Redis (36), Mailpit (41), RustFS (68), `grafana/otel-lgtm` in an optional profile (74), and a PostgreSQL replica in an optional profile (80).

**Order lifecycle.** Placing an order reserves stock. The store confirms it, which makes the sale final, or cancels it, which releases the stock. An order that is not confirmed in time expires and also releases its stock.

## Locked decisions

These are hard to reverse, would surprise a reader without context, and had real alternatives.

### 1. One package per business area, following DDD boundaries, checked in CI

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **One package per business area, with import rules checked in CI by import-linter** | good | good | good | good |
| One package per business area, with boundaries kept by convention only | good | mixed | mixed | good |
| Folders by technical layer: `routers/`, `models/`, `schemas/`, `services/` | mixed | poor | poor | good |

The answer added that the project should follow DDD and good patterns in general. Import rules are checked by import-linter once a second module exists.

- **Convention only** lost because, over this many steps, a stray import can slip through review unnoticed.
- **Folders by technical layer** lost because they have no business boundaries to enforce, and every feature is scattered over several folders.

Known limit: import-linter sees imports only. A raw SQL join or a foreign key across modules still passes and has to be caught in review.

### 2. DDD tactical patterns arrive in the middle, and only where rules exist

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **A DDD topic in the middle: after the consistency problems, before the job queue and outbox. It refactors only inventory and orders** | good | good | mixed | good |
| A DDD topic at the very end, after production readiness | good | mixed | mixed | good |
| No separate topic: the rich modules use tactical patterns from the day they are created | mixed | good | mixed | good |

Modules follow bounded contexts from the start, with plain service functions inside. The DDD topic comes after the consistency problems and before the outbox, and refactors only `inventory` and `orders`.

- **DDD at the very end** was the original idea in the discussion. It lost because domain events feed the outbox, so the outbox, retries and webhooks would be built one way and then rewritten.
- **DDD from the day each module is created** lost because the reader would have to learn it at the same time as FastAPI and SQLAlchemy.

### 3. Patterns: repositories, a custom unit of work, ports and adapters

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **Repositories: one per aggregate, in inventory and orders only** | good | good | good | good |
| **A custom unit of work class wrapped around the SQLAlchemy session** | mixed | mixed | good | good |
| **Ports and adapters for outside systems: payment provider and image storage** | good | good | good | good |
| Separate reads from writes: listings query the database directly instead of loading aggregates | good | good | mixed | good |

Also included, from the brief and earlier answers: bounded contexts, aggregates, value objects, domain events and the transactional outbox.

- **Repositories**: one per aggregate, in `inventory` and `orders` only.
- **Custom unit of work**: chosen against the recommendation, which was that the SQLAlchemy session already does this job. To avoid a wrapper with no purpose, it gets one task the session lacks: collecting domain events and saving them to the outbox in the same commit. The session is explained as a unit of work first, in step 13.
- **Ports and adapters**: for order messages and image storage.
- **Separate reads from writes** was not chosen. Listings in `catalog` are plain queries anyway.
- **Event sourcing, a command bus and generic base repositories** are left out because nothing in the project needs them.

### 4. Domain objects and database models are the same classes

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **The same classes: SQLAlchemy models that carry the business methods** | good | mixed | good | good |
| Plain Python classes, linked to tables by SQLAlchemy's imperative mapping | mixed | good | mixed | good |
| Two sets of classes, with hand-written conversion between them | mixed | good | mixed | mixed |

SQLAlchemy models carry the business methods. This is a deliberate compromise: the domain code imports SQLAlchemy.

- **Imperative mapping** lost because the project would use two mapping styles and type checkers see less.
- **Two sets of classes with conversion code** lost because every field is written three times and change tracking is lost.

### 5. JWT access tokens with rotating refresh tokens

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **Short-lived JWT access tokens, plus rotating refresh tokens stored in PostgreSQL** | good | good | mixed | good |
| Opaque session tokens stored on the server and looked up on every request | good | good | good | mixed |
| JWT access tokens only, with no refresh and no revocation | mixed | poor | poor | good |

Access tokens are short-lived. Refresh tokens are stored in PostgreSQL and replaced on every use, so that a stolen one can be detected.

- **Server-side sessions** are simpler and safer for many products, and step 31 says so. They lost because they cover less ground for a tutorial and need a lookup on every request.
- **JWT without refresh** lost because it cannot be revoked at all.

Known limit: an access token stays valid until it expires, even after logout. Step 32 shows this openly.

### 6. UUIDv7 primary keys everywhere

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **UUIDv7 everywhere: unique, and sorted by creation time** | mixed | good | good | mixed |
| `bigint` identity columns everywhere | good | mixed | mixed | good |
| `bigint` inside the database, plus a separate public UUID in the API | mixed | good | mixed | mixed |

The application can create a key before saving, which suits aggregates, events and idempotency.

- **`bigint` everywhere** lost because keys can be guessed and are known only after the insert.
- **`bigint` plus a public UUID** lost because every table carries two identities.

Known limits: longer IDs in commands, 16 bytes per key instead of 8, and the creation time can be read from the key.

### 7. Prices in whole minor units, one currency per store

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **Whole minor units (cents) plus a currency code, with one currency per store** | mixed | good | good | good |
| PostgreSQL `NUMERIC` and Python `Decimal`, plus a currency code, with one currency per store | good | good | mixed | good |
| Several currencies, with a price list per currency | mixed | good | poor | mixed |

A price is an integer amount plus a currency code. Field names state the unit, as in `amount_minor`. An order keeps the price at which it was placed.

- **`NUMERIC` and `Decimal`** lost because they need care with rounding and JSON.
- **Several currencies** lost because exchange and price rules teach nothing about FastAPI.

### 8. No payments; inventory is always active

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| Optional in the product: the MVP is finished first, then each one is added as a module that a setting turns on or off | good | good | mixed | good |
| Optional for the reader: they come as later topics that can be skipped, but once merged they are always active | mixed | good | good | good |
| Out of the project: no inventory and no payments, and the consistency topic uses other examples | mixed | mixed | good | good |

None of the three options was chosen as written. The answer was: "Ok, lets remove payments from the project at all. we will keep inventory, without optionals." This replaces the fake payment provider named in the brief. The lessons that depended on it move:

| Lesson | New place |
|---|---|
| Retries with backoff | Sending the order email (63) |
| Idempotency keys | A checkout submitted twice (54, 55) |
| Webhooks | Signed order notifications to a store's own system (72) |
| Ports and adapters | Order messages (41) and image storage (68) |

- **Optional modules switched by settings** lost because of the extra combinations to define and test.
- **Leaving inventory out as well** lost because overselling is the clearest race condition available.

### 9. Placing an order reserves stock, and unconfirmed orders expire

| Option | User experience | Technical correctness | Risk | Cost |
|---|---|---|---|---|
| **Placing an order reserves stock. The store confirms or cancels it, and unconfirmed orders expire and release the stock** | good | good | mixed | good |
| Placing an order takes the stock at once; the store can cancel and return it | good | good | good | good |
| Placing an order only checks the stock; it goes down when the store confirms | mixed | poor | poor | good |

- **Taking the stock at once** is simpler, but leaves scheduled jobs without a natural example.
- **Only checking the stock** lost because two orders can be accepted for the same item.

Known limit: a confirmation and an expiry can happen at the same moment. Step 67 tests that race.

## Routine choices

- **Length:** very small PRs, with each problem and its fix in separate PRs. The estimate was about 75 steps; see [Roadmap](#roadmap) for the actual count.
- **Learning async:** a short primer (11) before the first database session, and the full topic later (42 to 47).
- **Problem PRs stay green:** the failing test is marked `xfail(strict=True)`, and the fix PR removes the mark. Tests for races must force the order of events with controlled sessions, because a race that only sometimes happens would make strict mode flaky. Slow queries use a recorded query plan or load test instead.
- **Image storage:** RustFS, reached only through the standard S3 API. The recommendation was SeaweedFS, for its longer record.
- **Type checker:** mypy in strict mode, chosen because it is the most widely used.
- **Test database:** the PostgreSQL from Compose, in a separate test database. Each test rolls back, except concurrency tests, which commit and then clean up.
- **Versions:** Python 3.14 and PostgreSQL 18.
- **Observability display:** `grafana/otel-lgtm`, one container, in an optional Compose profile.
- **Sending orders:** email to the store and a confirmation to the customer, through Mailpit, behind a port that a messaging adapter could implement later.
- **Load testing:** Locust. Results are labelled as measured on one laptop, with the setup written down.
- **Topic order:** the MVP before the advanced topics, and observability before scalability.
- **Real time:** server-sent events, with Redis carrying updates between processes. The PR explains when WebSockets are the better choice.

## Working agreement

From the brief, except the second point, which changed when the roadmap was approved:

- One main concept per PR, aiming for under 300 changed lines of code, tests and configuration. The README, other documents, lockfiles and generated files don't count, and an explanation is never shortened to save lines.
- Every PR lists all the commands needed to rebuild its step by hand, from installing packages to publishing the branch.
- PRs are written one topic at a time. Inside a topic the branches are stacked: each PR targets the branch before it, so its diff shows only its own step. PRs are merged in order, and each one is pointed at `main` just before its merge. Merge commits only, and branches are never deleted.
- Every PR leaves the project runnable, with tests and lint passing, and tests its new behavior.
- PR descriptions use the eight sections of the brief plus **Build it by hand**, leaving out any that would be filler.
- The README index entry is added in a final commit once the PR URL is known. URLs are never invented.
- After the PRs of a topic are opened, work stops until they are reviewed. Merging and starting the next topic both need explicit approval.
- Only measured numbers are reported, and anything that failed or could not be verified is stated.
- Library versions and official docs are checked again in the step that introduces each library.
- This document and the approved `ROADMAP.md` are committed in step 01. From then on, `ROADMAP.md` is the plan that is kept up to date.

## Verified facts

Checked on 29 December 2026.

**Repository and machine**

- The repository is public at `angelprg/fast-api-in-depth`, with one commit and a one-line README. Merge commits are allowed, and branches are not deleted on merge.
- `gh` is signed in with access to the repository. Its token does not list the `workflow` scope.
- Installed: uv 0.13.7, Python 3.14.6, Docker 29.10.2 and Compose 5.8.1. The Docker daemon was not running.

**Latest releases on PyPI**

| Package | Version | Package | Version |
|---|---|---|---|
| FastAPI | 0.170.3 | pytest | 9.2.0 |
| Pydantic | 2.14.4 | mypy | 2.5.0 |
| SQLAlchemy | 2.1.10 | Ruff | 0.17.8 |
| Alembic | 1.20.1 | uv | 0.14.0 |
| asyncpg | 0.32.0 | Locust | 2.49.0 |
| redis (client) | 8.2.1 | pwdlib | 0.4.2 |

**Tools**

- The MinIO repository is archived, so it is not used.
- arq describes itself on PyPI as in maintenance-only mode. Taskiq, SAQ, streaQ, Celery, Dramatiq, RQ and Procrastinate all had repository activity between September and December 2026.
- RustFS released 1.1.0 on 18 December 2026. It has not been run for this project yet.
- mypy 2.5 in strict mode caught all five deliberate mistakes in a small FastAPI, Pydantic and SQLAlchemy sample on Python 3.14, without plugins. The sample used SQLAlchemy's dataclass mapping, which is what makes constructor arguments checkable.

## Risks

- **The project could stall.** 85 steps means 85 reviews. The milestones after steps 28, 41 and 72 leave a coherent project if it stops there.
- **The MVP can oversell.** Between steps 39 and 49 two buyers can reserve the last item. Step 39 must say so.
- **RustFS is young.** Its 1.x releases are recent. Step 68 checks uploads and step 69 checks presigned URLs before relying on them. Using only the S3 API keeps a replacement possible.
- **The DDD topic rewrites working code.** The tests from the consistency topic must pass unchanged through steps 56 to 59.
- **Laptop load tests are noisy.** Comparisons need the same setup and repeated runs.
- **Dependencies will move.** The tutorial will take long enough for new releases to appear. uv locks versions, and upgrades get their own PR.
- **Merging workflow files.** The missing `workflow` scope could stop `gh` from merging PRs that change GitHub Actions files. This has not been tested; merging on the website is the fallback.

## Deferred

No question was deferred on the page. These are left for later on purpose:

- **Which job queue to use:** compared and decided in step 62, as the brief asks.
- **A messaging adapter beside email:** reopened if the store needs a second channel. The port from step 41 allows it.
- **WebSockets:** reopened if a real two-way feature appears, such as a live board where staff claim orders.

## Settled after the interview

- **License:** MIT, added in step 01.
- **Length:** 85 steps, with none of the proposed cuts.
