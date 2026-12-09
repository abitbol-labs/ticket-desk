# Design

This document records the implemented experimental backend and MCP design. It separates agreed behavior from implementation recommendations and open decisions. See [Requirements](requirements.md) for the behavioral contract.

## Architecture

The backend lives in `src/ticket_desk/api/`, within the `ticket_desk` Python
package. Its tests and database fixtures live in `tests/api/`, including the
disposable database Compose file. Alembic remains in the root `migrations/`
directory and imports the API's models and configuration. The Uvicorn factory
entry point is `ticket_desk.api.main:create_app`.

```text
Consuming application ---- create / poll / close ----> Ticket-desk API
Approval caller --------- approve / reject ----------> Ticket-desk API
Future lightweight UI -------------------------------> Ticket-desk API
                                                            |
                                                   synchronous SQLAlchemy
                                                            |
                                                        PostgreSQL
```

Development Compose runs ticket-desk and PostgreSQL in separate containers. The consuming application owns execution and polling; ticket-desk owns ticket state and history. Cancellation is permitted only for open tickets.

Use synchronous FastAPI handlers for database operations and synchronous SQLAlchemy sessions. Alembic tracks schema changes. Async database access is not planned for the initial version.

### Current development environment

The `app` service builds from the Dockerfile and runs Uvicorn on container port 8000, published at `127.0.0.1:8000`. It connects to `db:5432` using explicit Compose environment variables and waits for the database health check. Local Uvicorn remains an alternative. Docker Compose runs PostgreSQL 18 as the `db` service, exposing port 5432 on `127.0.0.1`. A named `pgdata` volume is mounted at `/var/lib/postgresql` to preserve development data. The selected Python driver is Psycopg 3, installed with the `psycopg[binary]` extra.

Configuration, models, engine/session factories, application lifespan, the initial migration, creation/retrieval endpoints, schemas, and PostgreSQL model/API integration tests are implemented. All lifecycle endpoints are implemented with source-status checks inside their database updates. Listing with status/environment filtering and pagination is implemented. All lifecycle actions use conditional updates, with deterministic tests for repeated and competing actions. See the [README](../README.md) for running and testing instructions.

The Dockerfile uses Python 3.14 slim, installs uv through pip, copies only the API package, package metadata/lockfile, README, and Alembic files, and installs locked dependencies without the dev group. The app runs from `/app/.venv` with no source bind mount or reload. `.dockerignore` excludes `.env`, `.venv`, `.git`, `.tmp`, and caches. Migrations run explicitly through `docker compose exec app alembic upgrade head`. The app currently has no container health check; `/health` is an API-only check.

HTTP request/response handling and lifecycle transactions currently live in the ticket router, with separate schema and model modules. Additional service/repository abstractions remain optional.

Current modules are `config.py` for settings, `database.py` for `ModelBase` and engine/session factories, `tickets/models.py` for persistence models/enums, `tickets/schemas.py` for request/response models, and `tickets/router.py` for synchronous creation, retrieval, and lifecycle handlers. Configuration reads `DB_*` variables and a local `.env`; the port defaults to 5432 and is constrained to 1–65535. No separate service/repository layer is needed for the current small implementation.

`database.create_engine(settings)` builds a SQLAlchemy URL using `URL.create` with the `postgresql+psycopg` driver and returns a synchronous engine. Credentials are passed as separate URL components without manual encoding. The factory does not execute queries or create tables; connectivity is exercised separately by the integration test.

`database.create_session_factory(engine)` returns a synchronous `sessionmaker[Session]`. FastAPI's lifespan creates the engine, stores the factory at `app.state.session_factory`, and disposes of the engine in `finally`, including factory-construction failure. Engine creation does not open a connection. Each ticket handler uses a session context manager directly. Creation and lifecycle actions commit the ticket change and event together. All handlers convert ORM data to `TicketDetail` while the session is open so lazy event loading works; the returned Pydantic object is independent of the closed session. A reusable session dependency is an optional later refactor.

`main.py` exposes `create_app(settings: Settings | None = None)`. A supplied settings instance provides explicit configuration for tests or other callers; otherwise the factory instantiates `Settings`. There is no module-level application instance, so importing the module does not load settings. Uvicorn starts it in factory mode. App title and version come from settings; the version defaults to installed package metadata, and both values support environment overrides.

Settings trim host, user, and database names and reject blank values. Password values are preserved without trimming; they are required to be present but may currently be empty or whitespace-only. Default application creation requires database settings even though the health endpoint does not connect to PostgreSQL.

`Settings.app_environment` accepts `local`, `development`, `staging`, or
`production`; `Settings.app_runtime` accepts `local`, `docker`, or `kubernetes`.
Both use Literal validation and default to `local`. Their environment-variable
names are `APP_ENVIRONMENT` and `APP_RUNTIME`. The health handler reads them from
the selected Settings instance and returns `environment` and `runtime` alongside
title, version, and `status: "OK"`. These are explicit deployment labels, not
runtime detection or readiness checks, and are independent of ticket environments.
Compose forwards APP_ENVIRONMENT with a local fallback and fixes APP_RUNTIME to
docker. The local Kubernetes manifest explicitly sets local/kubernetes.

### Local Kubernetes deployment

An alternative Docker Desktop deployment is implemented under `infrastructure/kubernetes/`; see its [walkthrough](../infrastructure/kubernetes/README.md) for setup commands and verification. It uses separate API and PostgreSQL Deployments, each with one desired replica, and ClusterIP Services. The API connects to `postgres:5432`; local access uses port-forward from localhost:8001 to the API Service on port 8000.

The API imports `DB_USER`, `DB_PASSWORD`, and `DB_NAME` from the separately created `ticket-desk-db` Secret. PostgreSQL maps those same keys to its `POSTGRES_*` initialization variables. The API image is built locally as `ticket-desk-api:dev-1` and uses `imagePullPolicy: Never`; availability in the node's image store is required.

PostgreSQL mounts the `postgres-data` PVC at `/var/lib/postgresql`. The claim requests 1 GiB with ReadWriteOnce and uses the cluster's default StorageClass. The verified Docker Desktop class was `hostpath`, with reclaim policy Delete. PostgreSQL uses Recreate for Deployment updates; the API retains the default rolling update strategy, which can temporarily exceed one Pod during a rollout. This is a local single-instance database setup, without replication or backups.

Migrations run explicitly through `kubectl exec` in the API container. Neither Deployment has readiness or liveness probes, and API startup and `/health` do not check the database. The user confirmed migration execution and the create/approve/close/retrieve workflow on November 28, 2026. Persistence across PostgreSQL Pod replacement remains to be verified. The Kubernetes database is separate from Compose and automated-test storage.

## MCP component

`src/ticket_desk/mcp/server.py` creates `MCPServer("Ticket Desk")` using the
official `mcp` SDK (installed version 2.3.0; dependency `mcp[cli]>=2.3.0`).
`httpx2` is now a runtime dependency. Both tool functions are synchronous and
return the HTTP API's JSON as `dict[str, Any]`. They open and close an HTTP client
per call. The MCP component imports no API persistence models and performs no
SQL; the API remains the owner of ticket behavior.

```text
Codex or another MCP client
          | Streamable HTTP, localhost:8002/mcp
          v
Ticket Desk MCP server
          | HTTP, localhost:8000
          v
Ticket Desk API -> PostgreSQL
```

`get_ticket(ticket_id: int)` requests `/tickets/{ticket_id}` and returns full
history. `list_tickets(status: str | None = None, environment: str | None = None,
limit: int = 20, offset: int = 0)` requests `/tickets` and returns the pagination
envelope without event history. Status/environment are currently strings rather
than MCP schema enums; the API enforces their allowed values and pagination
bounds. Query parameters use `params=` and explicit `is not None` checks, ensuring
empty or delimiter-containing filter values reach API validation unchanged.

Both tools call `raise_for_status()`. Expected failures become SDK `ToolError`
instances with explicit exception chaining: `get_ticket` distinguishes 404;
other HTTP errors report their status; timeouts and request failures have separate
messages. Timeout handling precedes the broader request-error handler. Unexpected
exceptions retain the SDK's generic failure behavior. There are no write tools,
custom agent, PydanticAI dependency, or agent evaluation suite yet.

The current startup selects Streamable HTTP on `127.0.0.1:8002`; the API URL and
10-second HTTP timeout are hardcoded. Stdio was verified before this switch and
remains a commented alternative. There is no runtime transport selector, shared
client lifecycle, MCP deployment manifest, or MCP configuration model. The API
Dockerfile excludes MCP source. See the [README](../README.md#run-the-mcp-server)
for local startup and Codex registration.

December 1 verification used real stdio/HTTP MCP connections for `get_ticket`,
and a Python client over Streamable HTTP for both tools. Retrieval matched live
API data including history. Listing checks covered defaults, individual/combined
filters, pagination, empty pages, invalid status/limit, empty status, and an
ampersand-containing environment. A list-then-detail workflow also passed.
In-process MCP checks with simulated HTTP verified `get_ticket` success, 404,
timeout, connection failure, and 500 handling. Native Codex called `get_ticket`
successfully, but later session tool availability was intermittent; native Codex
list-then-detail remains unverified. No development ticket data was changed.

Those December 1 checks were ad hoc. On December 8, 13 automated tests in
`tests/mcp/test_server.py` passed, along with focused Ruff lint/format checks.
They use the SDK's in-memory `Client(mcp)` and mocked outbound HTTP responses or
exceptions. Coverage includes discovery, retrieval/history, 404, listing defaults
and explicit filters/pagination, preservation of empty status and delimiters in
environment parameters, simulated 422 responses, and timeout/connection/500
errors for both tools. Assertions verify request arguments and MCP result content.
Parameter forwarding is covered; actual HTTP encoding and API validation are not.
Neither a running API nor PostgreSQL is required. `tests/mcp/conftest.py` selects
the asyncio AnyIO backend. Test package markers distinguish the API and MCP
conftest modules for mypy.

The owner reported validation was good after fixing the duplicate-module error;
no new full-suite count or output was captured. The last recorded fresh-image
verification remains November 30. Next work is configurable API connection
settings and stable native client verification.
Creation tools and an agent workflow follow only after defining action boundaries.

## Data model

### `tickets`

| Column | Logical type | Notes |
| --- | --- | --- |
| `id` | Integer primary key | System-generated |
| `title` | String, up to 200 characters | Required; trimmed |
| `description` | Nullable string, up to 2,000 characters | Immutable after creation |
| `environment` | Enum | Required; `local`, `development`, `staging`, `production`; no default; immutable through the API |
| `created_at` | Timestamp | System-generated |
| `updated_at` | Timestamp | Maintained for successful changes |
| `status` | Enum | `open`, `approved`, `rejected`, `cancelled`, `closed` |
| `outcome` | Nullable enum | `success`, `failure`; null until closure |

`null` is absence of an outcome, not an enum member. The model declares a server default of `open` for status. The application validates subsequent transitions; the closing caller supplies the outcome.

### `ticket_events`

| Column | Logical type | Notes |
| --- | --- | --- |
| `id` | Integer primary key | System-generated |
| `ticket_id` | Integer foreign key | References `tickets.id`; indexed |
| `event_type` | Enum | `created`, `approved`, `rejected`, `cancelled`, `closed`; required without a default |
| `created_at` | Timestamp | System-generated event time |
| `actor` | String, up to 100 characters | Required, trimmed, unverified caller label |
| `system_message` | String, up to 200 characters | Generated by ticket-desk |
| `comment` | Nullable string, up to 1,000 characters | Client-provided; blank becomes null |
| `outcome` | Nullable enum | Result for a closure event; otherwise null |

History is designed as append-only: successful actions add entries rather than rewriting earlier events. No history-editing API is planned. Exact database enforcement remains an implementation decision.

### Implemented mapping decisions

- Both models use SQLAlchemy typed declarative mappings and generated integer primary keys.
- Native PostgreSQL enum types are named `ticket_status`, `ticket_event_type`, `ticket_outcome`, and `ticket_environment`. Both outcome columns use the same database type name. Explicit value mapping stores lowercase enum values.
- `ck_tickets_status_outcome` requires an outcome exactly when a ticket is closed. `ck_tickets_event_type_outcome` applies the same rule to closed events.
- `Ticket.events` and `TicketEvent.ticket` form a bidirectional one-to-many relationship. Loading `Ticket.events` orders results by `created_at`, then `id`, ascending. Explicit event queries must specify ordering themselves.
- Timestamps use `DateTime(timezone=True)` and a server default of `now()`. Ticket `updated_at` also uses SQLAlchemy `onupdate=func.now()`; this is not a PostgreSQL update trigger. Events have no `updated_at` column.

Initial revision `ed7e02d1108c` creates these tables and constraints. Upgrade and representative invalid-outcome rejection cases pass against PostgreSQL. The shared `ticket_outcome` type is created once. Downgrade drops both tables before removing all three enum types; downgrade execution is not yet tested. Input normalization is implemented in the request schema. Immutable fields are protected by the lack of an edit endpoint, not database constraints. All lifecycle handlers check the source status within their UPDATE statements, preventing stale status checks from authorizing competing transitions.

Revision `f72c8e90d1ac` follows the initial revision and is the current head. It explicitly creates `ticket_environment`, adds `tickets.environment` as nullable, backfills existing records to `local`, and enforces NOT NULL without a server default. Downgrade removes the column before the enum. Upgrade was confirmed against the Compose database and fresh integration databases; populated-row backfill assertions and downgrade/re-upgrade still lack dedicated tests.

Alembic's `migrations/env.py` imports the models to populate `ModelBase.metadata`. Online migrations load `Settings`, create an engine, run migrations through a connection, and dispose of the engine in `finally`. The offline function remains the generated template using the placeholder INI URL; offline SQL generation is not currently supported by this configuration.

Implemented system messages:

| Event | Message |
| --- | --- |
| `created` | `Ticket created.` |
| `approved` | `Ticket approved.` |
| `rejected` | `Ticket rejected.` |
| `cancelled` | `Ticket cancelled.` |
| `closed` | `Ticket closed.` (outcome is a separate field) |

Store the system message and client comment separately. A display can join them with a space when a client comment exists; the exact wording is not yet a fixed API contract.

## API surface

| Method | Path | Request data | Successful response |
| --- | --- | --- | --- |
| `POST` | `/tickets` | `title`, `environment`, optional `description`, `actor`, optional `comment` | Implemented: `201`, `TicketDetail` with creation event |
| `GET` | `/tickets` | Query: optional `status`, `environment`, `limit`, `offset` | Implemented: `200`, paginated tickets without history |
| `GET` | `/tickets/{id}` | Ticket ID | Implemented: `200`, `TicketDetail`; `404` if missing |
| `POST` | `/tickets/{id}/approve` | `actor`, optional `comment` | Implemented: `200`, updated ticket with full history |
| `POST` | `/tickets/{id}/reject` | `actor`, optional `comment` | Implemented: `200`, updated ticket with full history |
| `POST` | `/tickets/{id}/cancel` | `actor`, optional `comment` | Implemented: `200`, updated ticket with full history |
| `POST` | `/tickets/{id}/close` | `actor`, `outcome`, optional `comment` | Implemented: `200`, updated ticket with full history |

There is no general-purpose update endpoint. Clients perform explicit actions rather than directly assigning status, timestamps, or IDs.

All listed endpoints are implemented, along with `/health`. There is no API version prefix. Versioned router registration was discussed but deferred.

`TicketCreate` requires `TicketEnvironment` with no default, and the creation handler passes it to `Ticket`. `TicketRead` exposes it, so detail and list responses include it; events do not duplicate it.

`TicketCreate` trims title/actor before length validation, rejects blank required strings, converts blank comments to null, and preserves nonblank comments and descriptions. Optional omitted description/comment fields default to null. Unknown input fields are ignored by the current Pydantic default, not rejected. `TicketRead` contains ticket fields without history; `TicketEventRead` represents an event; `TicketDetail` extends `TicketRead` with `events`. Response schemas use `from_attributes=True`.

GET accepts an integer ID, including negative integers; a missing record returns `{"detail":"Ticket not found"}` with `404`. Standard FastAPI validation returns `422` for invalid request/path data. API tests cover invalid closure outcomes and invalid rejection/cancellation actor/comment inputs, asserting no stored changes. All action schemas have normalization and boundary tests.

`TicketApprove`, `TicketReject`, and `TicketCancel` require actor and accept optional comment. `TicketClose` adds a required, non-null `TicketOutcome`. Each schema currently defines its own actor/comment validators.

### Pagination

`GET /tickets?status=open&environment=staging&limit=20&offset=0` requests up to 20 open staging tickets, newest first. The response envelope is:

```json
{
  "items": [],
  "total": 0,
  "limit": 20,
  "offset": 0
}
```

`items` contains ticket objects without history. `total` is the number matching the filter before pagination. Without a status filter, all statuses are eligible; without an environment filter, all environments are eligible. Separate conditions combine the supplied filters with AND. The default limit is 20 and the maximum is 100.

Implemented validation defaults offset to zero, rejects negative offsets, and requires limits from 1 through 100. Invalid parameters, including unknown statuses or environments, return `422`. Results use `created_at DESC, id DESC` for deterministic ties. The item query uses SQL LIMIT/OFFSET; a separate COUNT query applies the same optional status and environment filters without pagination. Offset pagination is not a fixed snapshot: new tickets or status changes can shift results between requests.

### Conflicts

Repeated and invalid lifecycle actions return `409 Conflict`. Examples:

- `Cannot approve ticket with status 'approved'.`
- `Cannot cancel ticket with status 'approved'.`

Handlers return `Cannot {action} ticket with status '{status}'.` and leave data, timestamps, and history unchanged. These sequential conflict cases are integration-tested. A unified error envelope remains an open decision.

## Transactions and concurrent requests

Each creation or transition must persist the ticket change and history entry in one database transaction. A history insertion failure must roll back the ticket change as well.

All four actions use update(Ticket) with ID and source-status predicates and returning(Ticket). Approve/reject/cancel require OPEN; close requires APPROVED and sets CLOSED plus the supplied outcome in the same UPDATE. session.scalars(statement).one_or_none() returns the updated ORM object or None. On no match, a separate lookup distinguishes 404 from 409. The event is appended only after a successful update and shares its transaction. The handlers retain the existing straightforward pattern without a new service abstraction.

The native enums and check constraints validate each row; they do not enforce transitions or require a matching history row. Creation and all lifecycle handlers commit ticket and event together. Closure writes the supplied outcome to both records. Failure-injection tests now verify transaction rollback for creation and all lifecycle actions, including both closure outcomes. Competing transitions from the same source state have one winner; a valid sequence such as approval followed by closure can still succeed as two distinct transitions.

## Testing

Final milestone verification on November 30, 2026 passed 192 tests, Ruff lint and
format checks (27 files), and mypy (19 files). A separate live HTTP run used the
current Dockerfile, a fresh PostgreSQL database in temporary storage, explicit
local/docker metadata, and an ephemeral localhost port. It verified migrations,
health/docs/OpenAPI, all lifecycle paths including both closure outcomes,
history preservation on conflicts, list filters/pagination, representative
404/422 responses, and unchanged ticket/history responses after API restart.
The disposable verification stack was removed afterward. This supplements the
TestClient integration suite; it does not verify Kubernetes or database restart
durability. The bounded experimental v0.1 backend milestone is complete.

`tests/api/test_ticket_atomicity.py` injects a real PostgreSQL event-insert
failure in six cases: create, approve, reject, cancel, close-success, and
close-failure. A scoped TicketEvent before_insert listener queries the ticket
through the request's own connection, confirming that its INSERT/UPDATE has
already reached the database. It then sets system_message to 201 characters,
exceeding VARCHAR(200). Tests assert SQLAlchemy DataError with PostgreSQL SQLSTATE
22001, rather than mocking commit or failing request validation.

A fresh session verifies no ticket/event remains after failed creation, or exact
TicketDetail equality with the pre-action snapshot after a failed transition.
This includes timestamps, outcome, immutable fields, and all prior history.
The listener is removed in finally. Retrying through the same application then
succeeds, and another fresh session verifies the persisted response and one new
event. TestClient propagates the unhandled database exception; these tests do
not introduce or assert a custom HTTP 500 response. No application or migration
change was necessary. These listeners assume the suite's existing serial execution.

The parameterized lifecycle concurrency test locks the target ticket with SELECT FOR UPDATE in a separate transaction before starting two HTTP requests through TestClient. An autocommit observer polls pg_stat_activity and recursively follows pg_blocking_pids from the locking connection. Following the blocking chain accounts for one request waiting behind the other. The test releases the row only after observing two waiting ticket UPDATEs, guaranteeing database overlap rather than merely simultaneous request starts. PostgreSQL documents both direct lock blockers and wait-queue blockers in [pg_blocking_pids](https://www.postgresql.org/docs/18/functions-info.html).

Polling has a ten-second deadline and a short interval; each observation uses a fresh transaction snapshot. The lock transaction is nested inside the thread executor, so timeout/assertion failure releases the lock before executor shutdown waits for requests. Nine cases cover approve/approve, approve/reject, approve/cancel, reject/reject, reject/cancel, cancel/cancel, and close/close with success/success, failure/failure, and success/failure outcomes. The test expects one 200 and one 409, then checks the winner's status/outcome, retained environment and prior history, and exactly one new event with the winning actor, comment, system message, and outcome. Before implementing the new handlers, all eight additional cases reproduced duplicate successes. After the fixes, the full suite passed 186 tests; Ruff lint/format and mypy also passed. Event-insertion failure coverage and the subsequent final workflow verification are complete; see the November 30 results above.

Current coverage includes health, configuration, lifespan, creation-schema validation, PostgreSQL connectivity, ticket/event persistence and relationships, representative invalid outcome checks, both valid closing outcomes, and create/get plus all lifecycle API integration tests including missing-ticket handling, conflicts, and selected invalid requests. API tests use TestClient with explicit test settings and real PostgreSQL, not a deployed HTTP server. The POST test compares response IDs/values/timestamps with independently queried records and checks timestamp awareness and a two-second-tolerance request window.

The health test injects explicit settings and disables `.env` loading. It asserts HTTP 200 and the full response, including nondefault environment `staging` and runtime `docker`, proving configuration reaches the response. The focused health/configuration run passed 20 tests; the subsequent full suite passed 178. Default values, valid overrides, and invalid-value rejection for the new settings were checked manually; dedicated automated settings tests for those cases and environment-variable loading remain to be added. Dedicated coverage for importing without configuration and for the factory's default-settings path also remains to be added.

### Unit tests

Test allowed transitions, invalid transitions, outcome requirements, and field normalization without requiring PostgreSQL where practical.

### Integration tests

The implemented connection test uses a session-scoped Compose fixture, `tests/api/compose.test.yml`, and the separate `ticket-desk-test` project. PostgreSQL 18 listens on host port 5433 with disposable test credentials and temporary `tmpfs` storage. The fixture waits for readiness and attempts teardown in `finally`; both subprocess calls have timeouts. The test executes `SELECT 1` and disposes of its engine. The registered `integration` marker allows unit tests to run without Docker.

The current persistence/API test lifecycle is:

1. Start a dedicated PostgreSQL test container once for the test run.
2. Apply Alembic migrations to the empty database.
3. Yield a shared engine; individual tests create records and use their generated IDs.
4. Exercise API operations and committed database changes.
5. Remove the test container and its temporary data afterward.

The session-scoped `db_engine` fixture depends on `docker_compose` and `db_settings`. It runs migrations using explicit test environment variables, `check=True`, and a 60-second timeout, then creates an engine with dotenv loading disabled. Fixture teardown disposes of that engine before Docker teardown. The function-scoped `client` fixture creates a fresh app/TestClient with explicit test settings and lifespan cleanup. API apps create their own engines against the same test database. The local `approved_ticket` fixture prepares create/approve state for closure tests. Listing tests clear events and tickets before and after each test in the disposable database; other tests continue to use their own record IDs. Tests run serially. Fixed project name and port assume serial runs; parallel runs require isolation.

Environment coverage in the committed suite includes persisted/returned values, preservation during lifecycle actions, and a production-only listing test asserting the returned ID and filtered total. Dedicated suite cases for combined filters, environment-specific pagination, all four filter values, and invalid/missing environments remain to be added. Final live HTTP verification separately exercised a combined status/environment filter, all four creation environments, missing creation environment, and an invalid environment filter. Listing cleanup is module-scoped in applicability: a test in another module does not get that autouse fixture.

Remaining dedicated integration coverage includes:

- Migration downgrade/re-upgrade and detailed schema inspection beyond table existence.
- An event cannot reference a nonexistent ticket.
- History ordering resolves timestamp ties by ID (normal multi-event history is covered).
- Invalid create/approve requests leave no changes.

## Open decisions

- Whether to adopt a unified error envelope
- Database session timezone and API timestamp serialization policy; timezone-aware columns are implemented, and UTC serialization is recommended
- Additional indexes based on list queries and any database-level enforcement of append-only history
- Whether empty descriptions should become null (currently preserved); nonblank comments are preserved as supplied
- Further container improvements such as live reload and app readiness checks, when needed
- Handling tickets whose consuming application never reports completion

Authentication and a UI are future considerations, not prerequisites for this initial implementation.
