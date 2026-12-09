# ticket-desk

Ticket-desk is a small, experimental ticketing API for integrating applications with an approval workflow. Other applications run alongside it, create tickets, wait for an approval decision, perform work, and report the result.

For example, an infrastructure deployer can create a ticket, poll until a separate caller approves or rejects it, execute an approved deployment, and close the ticket with a success or failure outcome.

## Project status

The bounded experimental v0.1 backend milestone is complete as of November 30,
2026. Final checks passed: 192 tests, Ruff lint/format, and mypy. A freshly built
API image was also verified over real HTTP against an isolated, disposable
PostgreSQL database. This is an experimental integration target, not a claim of
production readiness or a published release.

The FastAPI application exposes a tested `/health` endpoint. Settings loading and validation are implemented and tested. Docker Compose runs the API and PostgreSQL for local development, and SQLAlchemy models define tickets and their events, including relationships and constraints.

Ticket creation and retrieval with history are implemented and tested against PostgreSQL. The project includes request/response schemas, engine/session factories, application lifespan cleanup, the initial Alembic migration, and ticket/event persistence and outcome-constraint tests. Approval, rejection, cancellation, and closure are implemented with history and transition checks. Tickets require an environment (`local`, `development`, `staging`, or `production`). Listing supports status/environment filtering and pagination. All lifecycle actions use conditional updates, with deterministic tests for repeated and competing actions. Database tables are created through migrations, not application startup.

Its scope is deliberately small: provide a standalone integration target for ticket creation, approval, and completion tracking.

As of December 1, 2026, a local, read-only MCP server exposes ticket listing and
retrieval through the existing HTTP API. It uses the official Python MCP SDK
and Streamable HTTP. Live MCP checks passed. As of December 8, 13 automated MCP
tests cover discovery, responses, parameter forwarding, and expected failures.
Configurable connection settings are next. See [Run the MCP server](#run-the-mcp-server).

## Initial scope

- Create tickets with immutable titles and descriptions.
- Retrieve individual tickets with their full history.
- Assign a required environment at creation and list tickets with pagination and optional status/environment filters.
- Approve, reject, or cancel open tickets.
- Close approved tickets with a success or failure outcome.
- Record every successful action with an actor, timestamp, system message, and optional client comment.

```text
open -> approved -> closed (success or failure)
open -> rejected
open -> cancelled
```

Approval authorizes work. Ticket-desk records decisions and results; the consuming application executes the work. Rejected and cancelled tickets have no execution outcome.

## Stack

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
- [Docker Desktop Kubernetes walkthrough](infrastructure/kubernetes/README.md): one API replica, PostgreSQL, persistent storage, credentials, migrations, and local access

## Local setup

### Source layout

The Python package remains `ticket_desk`, with the current backend under
`src/ticket_desk/api/`. API tests, their fixtures, and the disposable PostgreSQL
Compose file live under `tests/api/`. Alembic migrations remain in `migrations/`.
The MCP component lives alongside the API in `src/ticket_desk/mcp/`, with tests
under `tests/mcp/`. Empty `__init__.py` files in `tests/`, `tests/api/`, and
`tests/mcp/` give the two `conftest.py` files distinct module names for mypy.

The application entry point is `ticket_desk.api.main:create_app`. Rebuild existing
container images after this source-layout change. API routes and database schema
are unchanged; this refactor requires no new migration.

Prerequisites: uv, Python 3.14 or later, and Docker with the Compose plugin (for example, Docker Desktop running Linux containers). Run the following commands from the repository root. Examples use a POSIX-compatible shell, such as Bash.

Install the project and its development dependencies:

```sh
uv sync
```

Before starting the API or PostgreSQL, copy the configuration template if you do not already have a `.env` file:

```sh
cp .env.example .env
```

Edit `.env` and choose a local development password. Keep an existing `.env` rather than overwriting it. Git ignores `.env`; commit only the template, without real credentials. Compose reads these variables and passes database credentials to both services. The app receives its host and port explicitly from Compose; the `.env` file is excluded from the image.

### Database settings

`Settings` in `src/ticket_desk/api/config.py` reads environment variables and the UTF-8 `.env` file in the working directory. Environment variables take precedence over the file.

| Variable | Requirement | Local example |
| --- | --- | --- |
| `DB_HOST` | Required | `127.0.0.1` |
| `DB_PORT` | Integer from 1 to 65535; defaults to 5432 | `5432` |
| `DB_USER` | Required | `ticket_desk` |
| `DB_PASSWORD` | Required | Your local password |
| `DB_NAME` | Required | `ticket_desk` |

Host, user, and database names are trimmed and must not be empty or whitespace-only. The password must be present, but its value is preserved exactly; empty and whitespace-only passwords currently pass application settings validation. PostgreSQL has its own authentication and initialization requirements, so choose a nonempty local development password.

Compose maps `DB_USER`, `DB_PASSWORD`, and `DB_NAME` to the image's `POSTGRES_*` initialization variables. The current host port mapping is fixed at `127.0.0.1:5432`; changing `DB_PORT` alone does not change that mapping. The application container uses `DB_HOST=db` and `DB_PORT=5432` on the Compose network. These override the host-oriented settings in `.env`.

### Application settings and factory

| Variable | Allowed values | Default |
| --- | --- | --- |
| `APP_ENVIRONMENT` | `local`, `development`, `staging`, `production` | `local` |
| `APP_RUNTIME` | `local`, `docker`, `kubernetes` | `local` |

These settings describe the TicketDesk service and are returned as `environment`
and `runtime` by `/health`. They are explicitly configured, not automatically
detected. Invalid values fail settings validation at application creation.
The service environment is independent of each ticket's required `environment`,
which describes the requested work.

Both settings are documented with per-variable comments in `.env.example`.
Direct local runs read `.env`; environment variables take precedence. Compose
passes `APP_ENVIRONMENT: ${APP_ENVIRONMENT:-local}` and explicitly sets
`APP_RUNTIME: docker`. The Docker Desktop Kubernetes manifest sets
`APP_ENVIRONMENT: local` and `APP_RUNTIME: kubernetes` without reading `.env`.
Thus the default deployment pairs are local/local, local/docker, and
local/kubernetes, respectively. Recreate the service after configuration changes;
rebuild its image when application code changes.

`APP_TITLE` defaults to `Ticket Desk API`. `APP_VERSION` defaults to the installed `ticket-desk` package version, read through `importlib.metadata`; it can also be overridden through configuration. Update the release version in `pyproject.toml` and run `uv sync` to refresh installed package metadata.

`create_app` accepts an optional `Settings` instance. When none is supplied, it loads and validates settings during application creation. Importing `ticket_desk.api.main` does not create the application or instantiate settings. FastAPI and the health response use the selected settings' title and version.

The application lifespan creates an engine at startup and stores a session factory in `app.state.session_factory`. It disposes of the engine at shutdown, including when session-factory creation fails. Engine creation is lazy with respect to database connections: neither startup nor `/health` executes SQL. Each ticket handler opens and closes its own session and constructs the response before closing it, so related events can be loaded.

## Run the API and database with Compose

With `.env` configured, validate and start the services from the repository root:

```sh
docker compose config --quiet
docker compose up -d --build
docker compose exec app alembic upgrade head
docker compose exec app alembic current
docker compose ps
```

Compose builds `app` from the Dockerfile and waits for the `db` health check before starting it. Migrations are explicit; neither startup nor the database health check creates application tables. The app has no Compose health check, so an `Up` status only confirms its process is running.

Check the API and open its interactive Swagger UI:

```sh
curl -i http://127.0.0.1:8000/health
```

Visit <http://127.0.0.1:8000/docs> to create, fetch, approve, and close a ticket. Use separate open tickets to try rejection and cancellation. The UI supports manual requests without Postman. `/health` checks the API response, not database connectivity or migration state.

View logs or rebuild after code changes:

```sh
docker compose logs -f app
docker compose up -d --build app
```

Only the API package, package metadata/lockfile, README, and Alembic files are copied into the image; there is no bind mount or live reload. The Dockerfile uses `python:3.14-slim`, installs uv through pip, and runs `uv sync --locked --no-dev`. `.dockerignore` excludes local environments, secrets, Git data, caches, and `.tmp` context. Host-side uv and development dependencies are needed for local development/testing, not for running this Compose setup.

Stop and remove the containers without deleting development tickets:

```sh
docker compose down
```

The named `pgdata` volume retains existing records. Automated tests use a separate disposable database on port 5433; manual requests here use the development database on port 5432.

## Run on Docker Desktop Kubernetes (alternative)

The manifests under `infrastructure/kubernetes/` run one API replica and one PostgreSQL instance, with internal Services and a 1 GiB persistent volume claim. Follow the [step-by-step walkthrough](infrastructure/kubernetes/README.md) to create the database Secret, build the local API image, apply the resources, and run Alembic.

Local access uses `kubectl --context docker-desktop port-forward service/ticket-desk-api 8001:8000`; open <http://localhost:8001/docs> while it runs. Substitute port 8001 in the API examples below. This deployment has its own database storage, separate from Compose and the disposable test database. Kubernetes does not read the local `.env` or Compose configuration.

The local workflow was manually verified on November 28, 2026. Persistence across database Pod replacement remains untested. This setup has no readiness/liveness probes or automatic migrations; it remains experimental. See [stop, resume, and removal instructions](infrastructure/kubernetes/README.md#stop-resume-or-remove-the-environment) for pausing workloads, preserving database storage, or deliberately deleting it.

## Run the API locally (alternative)

Stop the Compose app first if it is running, because both modes use host port 8000:

```sh
docker compose stop app
```

Keep the database running and use `DB_HOST=127.0.0.1` in your local settings.

Start the development server:

```sh
uv run uvicorn ticket_desk.api.main:create_app --factory --reload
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
  "status": "OK",
  "environment": "local",
  "runtime": "local"
}
```

Interactive API documentation is available at <http://127.0.0.1:8000/docs>. Stop the server with `Ctrl+C`.

The example assumes the default title, installed version `0.1.0`, and a direct local run with default app settings. Compose reports `runtime: "docker"`; the local Kubernetes manifest configures `runtime: "kubernetes"`. The current health endpoint checks that the API can respond; it does not check database connectivity or verify the configured deployment labels. PostgreSQL is not needed to run this endpoint, but the default application factory still requires valid database settings at startup.

## Run the MCP server

The experimental MCP component provides two read-only tools:

| Tool | Inputs | Result |
| --- | --- | --- |
| `get_ticket` | Required integer `ticket_id` | Ticket details with full event history |
| `list_tickets` | Optional `status`, `environment`, `limit=20`, `offset=0` | `items`, matching `total`, `limit`, `offset`; items omit history |

Listing uses the API's newest-first order and combines filters with AND. The API
validates status/environment values, limit 1-100, and nonnegative offset. Only
`None` filters are omitted; supplied values are encoded using the HTTP client's
`params` argument. Use `get_ticket` to inspect a listed ticket's history.

With dependencies installed (`uv sync`), start the API/database using the earlier
Compose instructions and apply migrations. In a separate terminal at the repository
root, run:

```sh
uv run python -m ticket_desk.mcp.server
```

Keep this process running. The MCP endpoint is `http://127.0.0.1:8002/mcp`; the
server calls the API at `http://127.0.0.1:8000` with a 10-second HTTP client timeout.
These addresses and the timeout are currently hardcoded. Restart the MCP process
after code changes; there is no automatic reload. The active entry point uses
Streamable HTTP. Stdio was verified earlier, but is now only a commented startup
alternative, not a command-line transport option.

To register the endpoint with a locally installed Codex CLI:

```sh
codex mcp add ticket-desk --url http://127.0.0.1:8002/mcp
codex mcp get ticket-desk
```

If `codex` is not on PATH, invoke the executable by its full installation path,
or use the Codex extension's MCP server settings to add the same URL. For the
VS Code extension, check that the server is enabled, restart the extension after
registration, and start a new conversation if the tool catalog has not refreshed.
Registration alone does not prove the current conversation can call the tools.

Try: "List tickets using Ticket Desk, then retrieve the first ticket's history."
An MCP client must discover both tools and call them to verify the full workflow.

Expected HTTP failures become MCP tool errors: missing ticket, HTTP status code,
timeout, or inability to reach the API. The SDK may prefix these messages with
`Error executing tool <name>`. The server exposes no creation or lifecycle tools
and does not access PostgreSQL directly.

The current Dockerfile copies only the API component; Compose and Kubernetes do
not deploy the MCP server. Run MCP on the host for now. Authentication and shared
network deployment are not implemented.

On December 1, live Python MCP clients verified ticket retrieval, missing-ticket
handling, listing filters/pagination, invalid parameters, and the list-then-detail
workflow over Streamable HTTP against the running development API. Simulated
HTTP responses/failures separately verified `get_ticket` timeout, connection, and
HTTP 500 handling. Native Codex successfully called `get_ticket` once; subsequent
tool availability varied across session refreshes. The combined workflow has not
yet been verified through native Codex tools. These were ad hoc checks, not a
automated MCP suite; the November 30 backend results predate MCP. The December 8
automated coverage described below supplements these earlier live checks.

## Create and retrieve tickets

Start either the Compose stack or the local API with PostgreSQL, and apply migrations before using ticket endpoints. Create a ticket:

```sh
curl -i -X POST http://127.0.0.1:8000/tickets \
  -H 'Content-Type: application/json' \
  -d '{"title":"Deploy staging database","description":"Create a database for testing.","environment":"staging","actor":"infra-deployer","comment":"Requested for integration testing."}'
```

Expect `201 Created` and a ticket with an ID, `environment: "staging"`, `status: "open"`, `outcome: null`, timestamps, and an `events` array containing its creation event. The event records the actor, optional comment, and system message `Ticket created.`. Each POST creates another ticket.

Retrieve it using the returned ID (replace `1`):

```sh
curl -i http://127.0.0.1:8000/tickets/1
```

Expect `200 OK` with ticket details and history, or `404` with `{"detail":"Ticket not found"}` for a missing integer ID. These paths have no API version prefix. Listing is available at `GET /tickets`.

Creation also requires `environment`: exactly `local`, `development`, `staging`, or `production`. There is no default; missing, null, or unknown values return `422`. Environment appears in creation, detail, action, and list-item responses and cannot be edited through the API.

Creation requires a title and actor, trimmed before their 200- and 100-character limits are checked. Empty or whitespace-only values are rejected. Description is optional with a 2,000-character limit. Comment is optional with a 1,000-character limit; blank comments become null and nonblank text is preserved. Invalid request data uses FastAPI's standard `422` response.

## List tickets

```sh
curl 'http://127.0.0.1:8000/tickets?status=open&environment=staging&limit=10&offset=0'
```

The response contains `items` (tickets without history), `total` (all matching tickets before pagination), `limit`, and `offset`. Both `status` and `environment` are optional. Omit either to include all values of that field; supplying both selects tickets matching both. The item and total-count queries apply the same filters. Limit defaults to 20 and accepts 1-100; offset defaults to 0 and must be nonnegative. Tickets are newest first, with descending ID breaking timestamp ties. Empty databases, unmatched filters, and offsets past the last result return an empty `items` array with the appropriate total.

Invalid parameters return `422`. Item and count queries are separate; concurrent changes can affect their consistency, and offset pagination is not a snapshot across requests.

## Approve, close, reject, or cancel

Use the ID returned by creation in place of `1`. Approve an open ticket, then report the completed work:

```sh
curl -i -X POST http://127.0.0.1:8000/tickets/1/approve \
  -H 'Content-Type: application/json' \
  -d '{"actor":"reviewer","comment":"Approved for staging."}'

curl -i -X POST http://127.0.0.1:8000/tickets/1/close \
  -H 'Content-Type: application/json' \
  -d '{"actor":"infra-deployer","outcome":"success","comment":"Deployment completed."}'
```

Alternatively, POST to `/tickets/{id}/reject` or `/tickets/{id}/cancel` while the ticket is open, with an actor and optional comment. Rejection and cancellation leave the outcome null. Closure requires an approved ticket and an outcome of `success` or `failure`, recorded on both the ticket and closure event.

Successful actions return `200` with full history. Missing tickets return `404`; repeated or invalid transitions return `409` without modifying the ticket or history. Invalid request data returns `422`. Actor/comment validation follows the creation rules. All actions use conditional UPDATE with RETURNING: approve/reject/cancel require open status, and close requires approved status. Competing actions from the same source state produce one success and one conflict, with only the winning event persisted. Closure updates status and outcome together.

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

For the Compose app, use `docker compose exec app alembic upgrade head` and `docker compose exec app alembic current`. For host-side development, apply committed migrations and inspect the revision with:

```sh
uv run alembic upgrade head
uv run alembic current
```

The initial revision is `ed7e02d1108c`. It creates `tickets`, `ticket_events`, their enum types, outcome constraints, foreign key, and event ticket-ID index. Revision `f72c8e90d1ac` then adds the required `environment` column and its `ticket_environment` enum. After applying both, `current` should report `f72c8e90d1ac (head)`.

The environment migration explicitly creates the enum, adds a nullable column, backfills existing tickets to `local`, then enforces `NOT NULL`. This one-time backfill is not a default for future inserts. Its downgrade drops the column before dropping the enum, discarding environment values; downgrade execution remains untested. Rebuild existing application images to include the new model, migration, and request contract. Older callers must supply `environment`, and an older application that omits it cannot create tickets after this migration.

After changing model definitions, generate a new migration:

```sh
uv run alembic revision --autogenerate -m "describe the schema change"
```

Generation writes a script in `migrations/versions/`; it does not apply the schema changes. Review both `upgrade()` and `downgrade()` before running `upgrade head`. Do not generate another initial migration when setting up a checkout; apply the committed one.

The initial downgrade removes the tables before dropping their enum types. It deletes ticket data. Rollback execution has not yet been covered by an automated test. Offline SQL generation (`--sql`) is not configured yet: the generated offline function still reads the placeholder URL in `alembic.ini`. Online commands above use application settings instead.

## Tests and code checks

### MCP tests

Run the focused suite without Docker or a running API:

```sh
uv run pytest tests/mcp -q
```

As of December 8, 2026, all 13 MCP tests passed, along with Ruff lint and format
checks for the test file. The project owner subsequently reported validation was
good after resolving mypy's duplicate `conftest` module error with test package
markers; no new full-suite count or output is recorded here.

The tests use `mcp.client.Client(mcp)` in memory, AnyIO with the asyncio backend,
and a mocked outbound `httpx2.Client`. They cover tool discovery; retrieval with
history; missing tickets; listing defaults and explicit filters/pagination; empty
status and delimiter-containing environment values; and timeout, connection, and
HTTP 500 errors for both tools. Listing validation failures are simulated as 422
responses. Assertions check request arguments and MCP results, including error
messages. These tests do not exercise live HTTP transport, actual query encoding,
API validation/filtering, or PostgreSQL.

### Backend tests and project validation

Verified November 28, 2026: 178 tests passed against the disposable test database; Ruff lint/format and mypy passed. This is a snapshot of the environment-feature review, not a guarantee for later changes.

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

- `tests/api/test_health.py` passes explicit settings to the app factory, disables `.env` loading, and uses `TestClient` to check HTTP 200 and the complete health response. It supplies nondefault `staging`/`docker` values to verify that environment and runtime come from settings, alongside title, version, and status. It does not require a database connection.
- `tests/api/test_config.py` checks environment and temporary `.env` loading, environment precedence, required settings, blank host/user/database names, the default port, and port validation.
- `tests/api/test_lifespan.py` checks deferred engine creation, session-factory storage, and engine disposal during normal shutdown and failed startup, using mocks.
- `tests/api/test_ticket_schemas.py` checks title/actor trimming and blank rejection, blank-comment normalization, optional defaults, and field-length limits, and actor/comment validation for every action schema. Closure tests also cover required outcome values.

Dedicated tests for importing without configuration and for the factory's default-settings path remain to be added.

`tests/api/test_database.py` is marked `integration`. It builds an engine from explicit test settings with `.env` loading disabled, executes `SELECT 1`, checks the returned integer, and disposes of the engine in `finally`.

The session-scoped fixture in `tests/api/conftest.py` uses `tests/api/compose.test.yml` and Compose project `ticket-desk-test`. It starts PostgreSQL 18 on `127.0.0.1:5433`, with database `test_db`, user `test_user`, and disposable password `test_password`. These values are duplicated in the test settings fixture and Compose file and must stay aligned. Test data uses `tmpfs` at `/var/lib/postgresql`, separate from the development volume.

Startup uses `up -d --wait --wait-timeout 60` with a 120-second subprocess timeout. Teardown attempts `down` in `finally`, including after startup or test failure, with a 30-second timeout. Docker or provisioning failures fail the integration test. The fixed project name and port assume one test run at a time.

The function-scoped `client` fixture in `tests/api/conftest.py` creates a fresh app and TestClient per API test, including lifespan startup/shutdown. It depends on the migrated test database. Health/lifespan unit tests retain their separate setup without Docker.

The session-scoped `db_engine` fixture applies migrations once in a blocking subprocess with explicit test database variables, creates an engine from test settings with dotenv loading disabled, and disposes of it before container teardown. Rows remain between tests in a run; tests create their own records and use returned IDs rather than depending on earlier tests.

- `tests/api/test_ticket_model.py` verifies defaults, closed tickets requiring outcomes, open tickets rejecting an outcome, and successful persistence of both closing outcomes.
- `tests/api/test_ticket_event_model.py` verifies creation-event persistence and both relationship directions, the event/outcome constraint, and both valid closing outcomes.
- `tests/api/test_ticket_api.py` uses `TestClient` and the real test database to verify POST response and independent persistence, timezone-aware creation timestamps, GET with history, and missing-ticket `404`. The GET test creates its own ticket. It also covers all four lifecycle actions, both closing outcomes, unchanged data/history on conflicts, and invalid close/reject/cancel requests. These are in-process API integration tests, not deployed-container HTTP tests.

`tests/api/test_ticket_list.py` covers defaults, all status filters, total counts, page boundaries, empty results, timestamp/ID ordering, omitted history, and invalid query parameters. Its environment-filter test creates staging and production tickets and checks the exact production ID, one item, and `total == 1`. Its local cleanup fixture deletes events before tickets in the disposable test database only; it does not apply to tests in other modules.

Environment persistence and preservation across lifecycle actions are asserted in existing tests. Dedicated missing/null/invalid environment tests, all-value filter parametrization, combined status/environment filters, filtered pagination, and populated-database backfill regression coverage remain to be added.

The parameterized concurrency test holds the ticket row locked in a separate transaction, starts two requests, and waits until PostgreSQL reports both UPDATEs blocked behind that transaction (directly or through the other waiter). Only then does it release the lock. Nine cases cover every pair of approve/reject/cancel actions, including duplicates, and duplicate closes with matching or different outcomes. Each checks one 200 and one 409, the winning status/outcome, unchanged prior history and environment, and exactly one new event matching the winner's actor, comment, and outcome. Observation has a ten-second deadline; failure releases the lock before waiting for worker shutdown. Before the reject/cancel/close fixes, all eight added cases failed with two 200 responses; all nine pass with conditional updates.

`tests/api/test_ticket_atomicity.py` covers six event-insert failure cases: creation, approval, rejection, cancellation, and closure with each outcome. A temporary SQLAlchemy listener observes the ticket's pending write in the request transaction, then makes the event message exceed PostgreSQL's column length. The database rejects the event INSERT. Fresh sessions verify that failed creation leaves no ticket or event and failed actions preserve the complete prior ticket/history snapshot, including timestamps and outcome. The listener is removed in `finally`; retrying then succeeds and persists exactly one new event. These tests use the disposable database and TestClient's exception propagation, not a new HTTP error contract.

Explicit event timestamp-tie ordering, nonexistent-ticket foreign-key rejection, and downgrade/re-upgrade still need dedicated tests. Listing tests clear events and tickets before and after each test in the disposable database; other tests continue to use their own record IDs. Tests run serially. CI runs the full suite, including provisioning the test database.

Run lint, formatting validation, and type checks:

```sh
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
```

To apply formatting, run `uv run ruff format src tests`.

On Windows, `scripts\py_validate.cmd` checks lint, formatting, and types, then runs all tests, including integration tests requiring Docker. It does not modify source files and stops at the first failure. See [Scripts](scripts/README.md) for its behavior.

## Next implementation steps

Conditional updates, deterministic contention tests, event-insert rollback coverage,
and final backend container workflow verification are complete. The read-only MCP
server now calls the HTTP API for listing and retrieval, with 13 focused automated
tests. Next are configurable API connection settings and native Codex
verification of both tools together. Creation tools and a narrow agent workflow
with evaluations follow after defining action/approval boundaries. Extra
model/migration edge-case coverage remains deferred.

The November 30 backend container verification used a separate Compose project with temporary database
storage and an ephemeral localhost API port. It covered fresh migrations to
`f72c8e90d1ac`, health metadata, Swagger/OpenAPI, creation and retrieval in all four
environments, approval and both closure outcomes, rejection/cancellation, unchanged
history on conflicts, filters/pagination, representative 404/422 responses, and
retained ticket/history responses after API restart. The verification containers
and network were removed afterward. This was scripted HTTP verification of the
current Dockerfile, not a Kubernetes deployment or a database-restart durability test.
