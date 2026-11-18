# ticket-desk

Ticket-desk is a small, standalone ticketing API for practicing backend engineering and integrating learning projects with an approval workflow. Other applications run alongside it, create tickets, wait for an approval decision, perform work, and report the result.

For example, an infrastructure deployer can create a ticket, poll until a separate caller approves or rejects it, execute an approved deployment, and close the ticket with a success or failure outcome.

## Project status

The FastAPI application exposes a tested `/health` endpoint. Settings loading and validation are implemented and tested. Docker Compose runs PostgreSQL for local development, and SQLAlchemy models define tickets and their events, including relationships and constraints.

A settings-driven SQLAlchemy engine factory, session factory, application database lifespan, initial Alembic migration, and PostgreSQL connection and ticket-persistence integration tests are implemented. Startup creates the engine and stores the session factory; shutdown disposes of the engine. Request-scoped sessions, event-persistence and constraint tests, and ticket endpoints remain to be implemented. Database tables are created through migrations, not application startup.

The project is intended for hands-on learning, with the owner writing most of the implementation. Its scope is deliberately small: provide a reusable integration target rather than a complete service-management platform.

## Initial scope

- Create tickets with immutable titles and descriptions.
- Retrieve individual tickets with their full history.
- List tickets with pagination and an optional status filter.
- Approve, reject, or cancel open tickets.
- Close approved tickets with a success or failure outcome.
- Record every successful action with an actor, timestamp, system message, and optional client comment.

```text
open -> approved -> closed (success or failure)
open -> rejected
open -> cancelled
```

Approval authorizes work. Ticket-desk records decisions and results; the consuming application executes the work. Rejected and cancelled tickets have no execution outcome.

## Planned stack

- Python 3.14 or later; uv for project management
- FastAPI with synchronous handlers for database operations
- Synchronous SQLAlchemy for database access
- PostgreSQL for persistence
- Alembic for schema migrations
- Containerized application runtime

The initial version has no authentication. Every action requires a caller-provided actor label, which is recorded but not verified. A lightweight UI may be added later.

## Documentation

- [Requirements](docs/requirements.md): behavior, validation, lifecycle, and scope
- [Design](docs/design.md): architecture, data model, API, persistence, and testing

## Local setup

Prerequisites: uv, Python 3.14 or later, and Docker with the Compose plugin (for example, Docker Desktop running Linux containers). Run the following commands from the repository root. Examples use a POSIX-compatible shell, such as Bash.

Install the project and its development dependencies:

```sh
uv sync
```

Before starting the API or PostgreSQL, copy the configuration template if you do not already have a `.env` file:

```sh
cp .env.example .env
```

Edit `.env` and choose a local development password. Keep an existing `.env` rather than overwriting it. Git ignores `.env`; commit only the template, without real credentials. Compose reads these variables and passes the three PostgreSQL settings to the database container.

### Database settings

`Settings` in `src/ticket_desk/config.py` reads environment variables and the UTF-8 `.env` file in the working directory. Environment variables take precedence over the file.

| Variable | Requirement | Local example |
| --- | --- | --- |
| `DB_HOST` | Required | `127.0.0.1` |
| `DB_PORT` | Integer from 1 to 65535; defaults to 5432 | `5432` |
| `DB_USER` | Required | `ticket_desk` |
| `DB_PASSWORD` | Required | Your local password |
| `DB_NAME` | Required | `ticket_desk` |

Host, user, and database names are trimmed and must not be empty or whitespace-only. The password must be present, but its value is preserved exactly; empty and whitespace-only passwords currently pass application settings validation. PostgreSQL has its own authentication and initialization requirements, so choose a nonempty local development password.

Compose maps `DB_USER`, `DB_PASSWORD`, and `DB_NAME` to the image's `POSTGRES_*` initialization variables. The current host port mapping is fixed at `127.0.0.1:5432`; changing `DB_PORT` alone does not change that mapping. A future application container on the Compose network would use `db` as its database host.

### Application settings and factory

`APP_TITLE` defaults to `Ticket Desk API`. `APP_VERSION` defaults to the installed `ticket-desk` package version, read through `importlib.metadata`; it can also be overridden through configuration. Update the release version in `pyproject.toml` and run `uv sync` to refresh installed package metadata.

`create_app` accepts an optional `Settings` instance. When none is supplied, it loads and validates settings during application creation. Importing `ticket_desk.main` does not create the application or instantiate settings. FastAPI and the health response use the selected settings' title and version.

The application lifespan creates an engine at startup and stores a session factory in `app.state.session_factory`. It disposes of the engine at shutdown, including when session-factory creation fails. Engine creation is lazy with respect to database connections: neither startup nor `/health` executes SQL. Request-scoped session handling will be added with the ticket endpoints.

## Run and check the API

Start the development server:

```sh
uv run uvicorn ticket_desk.main:create_app --factory --reload
```

In a second terminal, check the health endpoint:

```sh
curl -i http://127.0.0.1:8000/health
```

Expect HTTP `200` and this JSON body:

```json
{
  "title": "Ticket Desk API",
  "version": "0.1.0",
  "status": "OK"
}
```

Interactive API documentation is available at <http://127.0.0.1:8000/docs>. Stop the server with `Ctrl+C`.

The example assumes the default title and installed version `0.1.0`. The current health endpoint checks that the API can respond; it does not check database connectivity. PostgreSQL is not needed to run this endpoint, but the default application factory still requires valid database settings at startup.

## Run and check PostgreSQL

Validate the Compose configuration without printing resolved credentials:

```sh
docker compose config --quiet
```

Start the database in the background. Compose pulls the image if needed:

```sh
docker compose up -d db
```

Inspect the container and its startup logs:

```sh
docker compose ps
docker compose logs --tail 50 db
```

Check whether PostgreSQL is accepting connections. These examples use the username and database name from `.env.example`; replace them if your `.env` uses different values:

```sh
docker compose exec db pg_isready -U ticket_desk -d ticket_desk
```

Expect an `accepting connections` message. If initialization is still in progress, check the logs and retry. This is a readiness check, not a password-authentication test.

Run a simple SQL query inside the container:

```sh
docker compose exec db psql -U ticket_desk -d ticket_desk -c "SELECT 1;"
```

Expect a single row containing `1`. These commands run the database tools directly inside the container, without an extra shell or local environment-variable expansion. This query uses the container's local database connection and does not verify a connection from the application.

For a database client running on your computer, use host `127.0.0.1`, port `5432`, and the database name, username, and password from `.env`. Apply the migrations below to create the ticket tables.

Stop the database while keeping its container and data:

```sh
docker compose stop db
```

To remove the Compose containers and network while preserving the named database volume:

```sh
docker compose down
```

Run `docker compose up -d db` to start it again. The `pgdata` named volume preserves development data across container recreation. Adding `--volumes` to `down` deletes that data; do not use it for a normal shutdown.

PostgreSQL initialization variables only create the user, password, and database when storage is empty. Changing `.env` afterward does not update an existing database account or rename the database.

## Database migrations

Run commands from the repository root with PostgreSQL running. Alembic's online configuration uses the same `Settings` and engine factory as the application, so environment variables override `.env`. Verify that these settings select the intended database.

Apply committed migrations and inspect the resulting revision:

```sh
uv run alembic upgrade head
uv run alembic current
```

The initial revision is `ed7e02d1108c`. It creates `tickets`, `ticket_events`, their enum types, outcome constraints, foreign key, and event ticket-ID index. After applying it, `current` should report that revision as `(head)` until newer migrations are added.

After changing model definitions, generate a new migration:

```sh
uv run alembic revision --autogenerate -m "describe the schema change"
```

Generation writes a script in `migrations/versions/`; it does not apply the schema changes. Review both `upgrade()` and `downgrade()` before running `upgrade head`. Do not generate another initial migration when setting up a checkout; apply the committed one.

The initial downgrade removes the tables before dropping their enum types. It deletes ticket data. Rollback execution has not yet been covered by an automated test. Offline SQL generation (`--sql`) is not configured yet: the generated offline function still reads the placeholder URL in `alembic.ini`. Online commands above use application settings instead.

## Tests and code checks

Run the full test suite with Docker running and host port 5433 available:

```sh
uv run pytest -q
```

The integration fixture starts and removes its own PostgreSQL container; you do not need to run Compose manually. Run either group separately:

```sh
uv run pytest -m "not integration" -q
uv run pytest -m integration -v
```

Unit tests require neither Docker nor a running Uvicorn server:

- `tests/test_health.py` passes explicit settings to the app factory, disables `.env` loading, and uses `TestClient` to check the configured health response.
- `tests/test_config.py` checks environment and temporary `.env` loading, environment precedence, required settings, blank host/user/database names, the default port, and port validation.
- `tests/test_lifespan.py` checks deferred engine creation, session-factory storage, and engine disposal during normal shutdown and failed startup, using mocks.

Dedicated tests for importing without configuration and for the factory's default-settings path remain to be added.

`tests/test_database.py` is marked `integration`. It builds an engine from explicit test settings with `.env` loading disabled, executes `SELECT 1`, checks the returned integer, and disposes of the engine in `finally`.

The session-scoped fixture in `tests/conftest.py` uses `tests/compose.test.yml` and Compose project `ticket-desk-test`. It starts PostgreSQL 18 on `127.0.0.1:5433`, with database `test_db`, user `test_user`, and disposable password `test_password`. These values are duplicated in the test settings fixture and Compose file and must stay aligned. Test data uses `tmpfs` at `/var/lib/postgresql`, separate from the development volume.

Startup uses `up -d --wait --wait-timeout 60` with a 120-second subprocess timeout. Teardown attempts `down` in `finally`, including after startup or test failure, with a 30-second timeout. Docker or provisioning failures fail the integration test. The fixed project name and port assume one test run at a time.

`tests/test_ticket_model.py` applies `alembic upgrade head` in a blocking subprocess with all five test database variables explicitly supplied through `env`. It then creates its engine from explicit test settings with dotenv loading disabled. The test checks both tables exist, commits a ticket, retrieves it in a new session, and verifies its title, description, open status, null outcome, and populated timestamps.

Migrations currently run inside that test, not in a shared migration fixture. The inserted row remains until the disposable database is torn down. Shared migration setup and table cleanup can be introduced as more persistence tests are added. Event persistence, invalid-data constraints, relationship ordering, downgrade/re-upgrade, and workflow transactions are not yet tested. CI runs the full suite, including provisioning the test database.

Run lint, formatting validation, and type checks:

```sh
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src tests
```

To apply formatting, run `uv run ruff format src tests`.

On Windows, `scripts\py_validate.cmd` checks lint, formatting, and types, then runs all tests, including integration tests requiring Docker. It does not modify source files and stops at the first failure. See [Scripts](scripts/README.md) for its behavior.

## Next implementation steps

1. Add event persistence and PostgreSQL constraint tests, followed by relationship/history-ordering coverage.
2. Extend test setup with shared migrations and table cleanup when additional persistence tests need them; verify migration rollback/re-upgrade on disposable data.
3. Add request-scoped sessions and implement ticket creation and retrieval, followed by lifecycle actions and listing.
