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

Configuration, models, engine/session factories, application lifespan, the initial migration, creation/retrieval endpoints, schemas, and PostgreSQL model/API integration tests are implemented. All lifecycle endpoints are implemented with source-status checks inside their database updates. Listing with status/environment filtering and pagination is implemented. All lifecycle actions use conditional updates, with deterministic tests for repeated and competing actions. See the [Development](development.md) and [Testing](testing.md) for running and testing instructions.

The Dockerfile uses Python 3.14 slim, installs uv through pip, copies the API package and shared `ticket_desk/types.py`, package metadata/lockfile, README, and Alembic files, and installs locked dependencies without the dev group. The app runs from `/app/.venv` with no source bind mount or reload. `.dockerignore` excludes `.env`, `.venv`, `.git`, `.tmp`, and caches. Migrations run explicitly through `docker compose exec app alembic upgrade head`. The app currently has no container health check; `/health` is an API-only check.

HTTP request/response handling and lifecycle transactions currently live in the ticket router, with separate schema and model modules. Additional service/repository abstractions remain optional.

Current modules are `config.py` for settings, `database.py` for `ModelBase` and engine/session factories, `tickets/models.py` for persistence models and `TicketEventType`, package-level `types.py` for shared ticket environment/status/outcome enums, `tickets/schemas.py` for request/response models, and `tickets/router.py` for synchronous creation, retrieval, and lifecycle handlers. Configuration reads `DB_*` variables and a local `.env`; the port defaults to 5432 and is constrained to 1–65535. No separate service/repository layer is needed for the current small implementation.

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

## CLI component

The Click entry point `ticket_desk.cli.main:cli` provides `get TICKET_ID`, `create`
with named field options, `list` with filter/pagination options, and
`approve TICKET_ID --actor NAME [--comment TEXT]`, plus
`close TICKET_ID --actor NAME --outcome success|failure [--comment TEXT]`.
Rejection is exposed as `reject TICKET_ID --actor NAME [--comment TEXT]`.
Each command loads CLI settings, constructs an internal `TicketDeskClient` with
explicit URL/timeout values, and translates HTTP status, timeout, and connection
errors into Click errors. The client handles HTTP and returns JSON dictionaries;
it has no Click or persistence dependencies. MCP does not yet share this client.
Creation sends one POST request, omitting absent optional fields. Click validates
required options, blank titles/actors, and environment choices; the API enforces
field limits. Standard creation, approval, rejection, and closure 422 responses become field-level Click errors.
Approval uses `approve_ticket(ticket_id, actor, comment=None)` to send one POST
to `/tickets/{ticket_id}/approve`, omitting the comment only when it is `None`.
Click rejects nonpositive/noninteger IDs and blank actors before client creation.
The API owns transition validation and event persistence. Approval displays the
returned ticket with history; 404 becomes a missing-ticket error and 409 displays
the API conflict detail.
Cancellation is exposed as `cancel TICKET_ID --actor NAME [--comment TEXT]` and
calls `cancel_ticket(ticket_id, actor, comment=None)`. It posts actor and any
supplied comment to `/tickets/{ticket_id}/cancel`, validates a positive ID and
nonblank actor locally, and handles 404/409/422 like approval. The API owns the
open-to-cancelled transition and history, leaving outcome null. No ownership
check is implemented yet.
Rejection calls `reject_ticket(ticket_id, actor, comment=None)` and posts actor
and any supplied comment to `/tickets/{ticket_id}/reject`. Click validates a
positive ID and nonblank actor; the API owns the open-to-rejected transition
and event persistence. The client omits only `None` comments, preserves supplied
strings, and returns decoded JSON. The command handles 404/409/422 like approval
and prints the returned ticket with history. Outcome remains null.
Listing calls `list_tickets(limit, offset, status=None, environment=None)` and
sends one GET to `/tickets` using encoded query parameters. The command defaults
to limit 20 and offset 0; the client requires both explicitly. Click enforces
limit 1–100, offset >= 0, and case-insensitive status/environment choices. The
client serializes supplied enums by value and omits absent filters. It returns
the API pagination envelope unchanged, including empty pages; unsuccessful HTTP
statuses use the generic status-code error. The CLI does not fetch further pages.
Closure calls `close_ticket(ticket_id, actor, outcome, comment=None)` and posts
actor, outcome, and any supplied comment to `/tickets/{ticket_id}/close`.
Click requires a positive ID, nonblank actor, and a case-insensitive outcome
choice. `TicketOutcome` is a string enum serialized as `success` or `failure`.
The API owns the approved-to-closed transition and persists the outcome on both
ticket and event. The CLI prints the returned history and handles 404/409/422
like approval. No workflow or persistence logic is duplicated in the client.
The CLI and client import `TicketEnvironment`, `TicketStatus`, and `TicketOutcome` from
`ticket_desk/types.py`; API models, schemas, and routes use those same definitions.
`TicketEventType` remains in `tickets/models.py`. Enum values and PostgreSQL type
names are unchanged, so this refactor requires no migration. Rebuild the API image
to include the shared module.
The initial CLI command set is complete. See the [CLI guide](cli.md) for behavior,
configuration, and current limitations.

### Planned authentication architecture

The next phase is a single shared organization with an application-owned
Keycloak service and a separate identity database. Ticket Desk PostgreSQL will
own application users, roles, permissions, and ticket ownership. The API will
validate tokens and map issuer/subject identifiers to application users; it will
derive audit actors from that identity and prohibit approval of one's own ticket.
Role details and identity migration require implementation design.

After API authentication is in place, the CLI will add browser-based login,
logout, secure token storage using Python `keyring`, refresh handling, and bearer
tokens on requests. Token/session durations remain configuration decisions.
The future web UI will use the same API authorization rules. MCP authentication
requires a separate design preserving caller identity. None of these features
are implemented by the current CLI milestone.

## MCP component

`src/ticket_desk/mcp/server.py` exposes `create_server(settings=None)`, which
creates `MCPServer("Ticket Desk")` using the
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

The current startup selects Streamable HTTP on `127.0.0.1:8002`. The API URL and
timeout come from a separate Pydantic settings model; defaults remain localhost
port 8000 and 10 seconds. The factory registers both tools as closures over its
selected settings and accepts explicit settings for tests. Stdio was verified before this switch and
remains a commented alternative. There is no runtime transport selector, shared
client lifecycle or MCP deployment manifest. See [MCP settings](mcp.md#api-connection-settings)
for the shared dotenv configuration and validation. The API
Dockerfile excludes MCP source. See the [MCP guide](mcp.md)
for local startup and Codex registration.

See the [MCP guide](mcp.md) for native-client verification status and next steps,
and [Testing](testing.md#mcp-tests) for automated coverage and its limits.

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

See [Testing and verification](testing.md) for commands, coverage, concurrency
and rollback test design, dated results, and remaining gaps. API integration
tests use isolated PostgreSQL; MCP tests use in-memory connections and mocked HTTP.

## Open decisions

- Whether to adopt a unified error envelope
- Database session timezone and API timestamp serialization policy; timezone-aware columns are implemented, and UTC serialization is recommended
- Additional indexes based on list queries and any database-level enforcement of append-only history
- Whether empty descriptions should become null (currently preserved); nonblank comments are preserved as supplied
- Further container improvements such as live reload and app readiness checks, when needed
- Handling tickets whose consuming application never reports completion

Authentication and a UI are future considerations, not prerequisites for this initial implementation.
