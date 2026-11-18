# Design

This is the planned design for the initial version. It separates agreed behavior from implementation recommendations and open decisions. See [Requirements](requirements.md) for the behavioral contract.

## Architecture

```text
Consuming application ---- create / poll / close ----> Ticket-desk API
Approval caller --------- approve / reject ----------> Ticket-desk API
Future lightweight UI -------------------------------> Ticket-desk API
                                                            |
                                                   synchronous SQLAlchemy
                                                            |
                                                        PostgreSQL
```

Ticket-desk runs independently in a container. PostgreSQL provides persistence. The consuming application owns execution and polling; ticket-desk owns ticket state and history. Cancellation is another API action, permitted only for open tickets.

Use synchronous FastAPI handlers for database operations and synchronous SQLAlchemy sessions. Alembic tracks schema changes. Async database access is not planned for the initial version.

### Current development environment

The FastAPI health endpoint currently runs locally through Uvicorn. Docker Compose runs PostgreSQL 18 as the `db` service, exposing port 5432 on `127.0.0.1`. A named `pgdata` volume is mounted at `/var/lib/postgresql` to preserve development data. The selected Python driver is Psycopg 3, installed with the `psycopg[binary]` extra.

Configuration loading, SQLAlchemy models, engine/session factories, application database lifespan, the initial Alembic migration, and disposable PostgreSQL connection/ticket-persistence tests are implemented. Request-scoped sessions, event and constraint tests, ticket workflows, and application containerization remain to be implemented. See the [README](../README.md) for current running and testing instructions.

Recommended code boundaries are HTTP request/response handling, workflow rules, and persistence. These boundaries should remain small; the exact module layout is still to be chosen.

Current modules are `config.py` for Pydantic Settings, `database.py` for the shared declarative `ModelBase` and engine factory, and `tickets/models.py` for `Ticket`, `TicketEvent`, and their Python enums. Configuration reads `DB_*` variables and a local `.env`; the port defaults to 5432 and is constrained to 1–65535. Workflow and request-validation modules are not implemented yet.

`database.create_engine(settings)` builds a SQLAlchemy URL using `URL.create` with the `postgresql+psycopg` driver and returns a synchronous engine. Credentials are passed as separate URL components without manual encoding. The factory does not execute queries or create tables; connectivity is exercised separately by the integration test.

`database.create_session_factory(engine)` returns a synchronous `sessionmaker[Session]`. The FastAPI lifespan creates the engine at startup, stores the factory at `app.state.session_factory`, and disposes of the engine in `finally`. Engine cleanup also occurs if creating the session factory fails. Application creation itself does not create an engine, and startup does not open a database connection. The health endpoint remains independent of database availability. Per-request session creation, closure, and transaction boundaries remain to be implemented.

`main.py` exposes `create_app(settings: Settings | None = None)`. A supplied settings instance provides explicit configuration for tests or other callers; otherwise the factory instantiates `Settings`. There is no module-level application instance, so importing the module does not load settings. Uvicorn starts it in factory mode. App title and version come from settings; the version defaults to installed package metadata, and both values support environment overrides.

Settings trim host, user, and database names and reject blank values. Password values are preserved without trimming; they are required to be present but may currently be empty or whitespace-only. Default application creation requires database settings even though the health endpoint does not connect to PostgreSQL.

## Data model

### `tickets`

| Column | Logical type | Notes |
| --- | --- | --- |
| `id` | Integer primary key | System-generated |
| `title` | String, up to 200 characters | Required; trimmed |
| `description` | Nullable string, up to 2,000 characters | Immutable after creation |
| `created_at` | Timestamp | System-generated |
| `updated_at` | Timestamp | Maintained for successful changes |
| `status` | Enum | `open`, `approved`, `rejected`, `cancelled`, `closed` |
| `outcome` | Nullable enum | `success`, `failure`; null until closure |

`null` is absence of an outcome, not an enum member. The model declares a server default of `open` for status. The application will validate subsequent transitions; the closing caller supplies the outcome.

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
- Native PostgreSQL enum types are named `ticket_status`, `ticket_event_type`, and `ticket_outcome`. Both outcome columns use the same database type name. Explicit value mapping stores lowercase enum values.
- `ck_tickets_status_outcome` requires an outcome exactly when a ticket is closed. `ck_tickets_event_type_outcome` applies the same rule to closed events.
- `Ticket.events` and `TicketEvent.ticket` form a bidirectional one-to-many relationship. Loading `Ticket.events` orders results by `created_at`, then `id`, ascending. Explicit event queries must specify ordering themselves.
- Timestamps use `DateTime(timezone=True)` and a server default of `now()`. Ticket `updated_at` also uses SQLAlchemy `onupdate=func.now()`; this is not a PostgreSQL update trigger. Events have no `updated_at` column.

Initial revision `ed7e02d1108c` creates these tables and constraints. Its upgrade has passed against the disposable PostgreSQL database; the shared `ticket_outcome` type is created once. Downgrade drops both tables before explicitly removing all three enum types. Downgrade execution and invalid-data rejection are not yet integration-tested. Input trimming, blank-value handling, title/description immutability, and allowed transitions are application requirements, not behavior enforced by these model definitions.

Alembic's `migrations/env.py` imports the models to populate `ModelBase.metadata`. Online migrations load `Settings`, create an engine, run migrations through a connection, and dispose of the engine in `finally`. The offline function remains the generated template using the placeholder INI URL; offline SQL generation is not currently supported by this configuration.

Suggested system messages:

| Event | Message |
| --- | --- |
| `created` | `Ticket created.` |
| `approved` | `Ticket approved.` |
| `rejected` | `Ticket rejected.` |
| `cancelled` | `Ticket cancelled.` |
| `closed` | `Ticket closed with outcome: success.` or the failure equivalent |

Store the system message and client comment separately. A display can join them with a space when a client comment exists; the exact wording is not yet a fixed API contract.

## API surface

| Method | Path | Request data | Successful response |
| --- | --- | --- | --- |
| `POST` | `/tickets` | `title`, optional `description`, `actor`, optional `comment` | Creation response shape to confirm |
| `GET` | `/tickets` | Query: optional `status`, `limit`, `offset` | Paginated tickets without history |
| `GET` | `/tickets/{id}` | Ticket ID | Ticket with full history |
| `POST` | `/tickets/{id}/approve` | `actor`, optional `comment` | Updated ticket with full history |
| `POST` | `/tickets/{id}/reject` | `actor`, optional `comment` | Updated ticket with full history |
| `POST` | `/tickets/{id}/cancel` | `actor`, optional `comment` | Updated ticket with full history |
| `POST` | `/tickets/{id}/close` | `actor`, `outcome`, optional `comment` | Updated ticket with full history |

There is no general-purpose update endpoint. Clients perform explicit actions rather than directly assigning status, timestamps, or IDs.

### Pagination

`GET /tickets?status=open&limit=20&offset=0` requests up to 20 open tickets, newest first. The response envelope is:

```json
{
  "items": [],
  "total": 0,
  "limit": 20,
  "offset": 0
}
```

`items` contains ticket objects without history. `total` is the number matching the filter before pagination. Without a status filter, all statuses are eligible. The default limit is 20 and the maximum is 100.

Recommended details to confirm: default offset of zero, reject negative offsets, require limits from 1 through 100, and order by `created_at DESC, id DESC` for deterministic ties. Offset pagination is not a fixed snapshot: new tickets or status changes can shift results between requests.

### Conflicts

Repeated and invalid lifecycle actions return `409 Conflict`. Examples:

- `Ticket is already approved.`
- `Cannot cancel a ticket with status 'approved'. Cancellation is only allowed while open.`

These requests do not update timestamps or append history. Exact error response structure, missing-ticket handling, validation responses, and success codes remain to be defined.

## Transactions and concurrent requests

Each creation or transition must persist the ticket change and history entry in one database transaction. A history insertion failure must roll back the ticket change as well.

Concurrent callers must not both act successfully on the same previously open state. Implementation options include locking the ticket row during a transaction or using a conditional update that checks the expected status. The mechanism is still to be selected and tested against PostgreSQL.

The models declare native enums and status/outcome check constraints as described above. Those constraints validate each row; they do not enforce transitions from a previous status or require a corresponding history row. Transactional workflow logic remains to be implemented.

## Testing

Current automated coverage includes the health response, configuration loading/validation, application lifespan startup/cleanup, PostgreSQL connectivity, and ticket persistence with defaults after applying the initial migration. Lifespan tests use mocks; both database tests use real PostgreSQL.

The health test injects explicit settings and disables `.env` loading. Dedicated coverage for importing without configuration and for the factory's default-settings path remains to be added.

### Unit tests

Test allowed transitions, invalid transitions, outcome requirements, and field normalization without requiring PostgreSQL where practical.

### Integration tests

The implemented connection test uses a session-scoped Compose fixture, `tests/compose.test.yml`, and the separate `ticket-desk-test` project. PostgreSQL 18 listens on host port 5433 with disposable test credentials and temporary `tmpfs` storage. The fixture waits for readiness and attempts teardown in `finally`; both subprocess calls have timeouts. The test executes `SELECT 1` and disposes of its engine. The registered `integration` marker allows unit tests to run without Docker.

The planned persistence-test lifecycle builds on this setup:

1. Start a dedicated PostgreSQL test container once for the test run.
2. Apply Alembic migrations to the empty database.
3. Clear tables between tests, respecting foreign-key relationships.
4. Exercise API operations and committed database changes.
5. Remove the test container and its temporary data afterward.

Separate test connection settings and temporary storage are implemented with Docker Compose. `test_ticket_persists_with_defaults` runs migrations through `subprocess.run` with explicit test DB environment variables, `check=True`, and a 60-second timeout. Its Python engine also receives explicit test settings with dotenv loading disabled. It verifies both tables, commits a ticket, retrieves it in another session, and asserts values and populated timestamps. The engine is disposed in `finally`.

Migration setup currently lives in that test. Shared migration fixtures and table cleanup remain to be added as the test suite grows. The fixed project name and port assume serial test runs; parallel runs would require isolated projects/ports, and parallel persistence tests would also require separate databases or schemas.

Meaningful integration cases include:

- Applying migrations to an empty PostgreSQL database creates both tables, enum types, constraints, and the event foreign-key index.
- Inserting a ticket generates its ID and timestamps, with open status and null outcome.
- Invalid ticket and event outcome combinations are rejected by database constraints.
- An event cannot reference a nonexistent ticket.
- Relationships load the expected ticket/events, and history ordering resolves timestamp ties by ID.
- Creation produces an open ticket and a history entry.
- Approval followed by closure records the supplied success or failure outcome.
- Rejection and cancellation preserve a null outcome.
- Repeated and invalid actions leave the ticket, timestamps, and history unchanged.
- A failed history insertion rolls back the associated ticket change.
- Concurrent conflicting actions cannot both succeed.
- Detail responses include history; list responses omit it and honor filtering and pagination.

## Open decisions

- Exact request/response schemas, creation response, success codes, and error envelope
- Database session timezone and API timestamp serialization policy; timezone-aware columns are implemented, and UTC serialization is recommended
- Additional indexes based on list queries and any database-level enforcement of append-only history
- Transaction concurrency mechanism and SQLAlchemy session lifetime
- Pagination edge validation and deterministic sort tie-breaker
- Whether empty descriptions become null and how nonblank comments are normalized before length validation
- Application container setup and test-container orchestration
- Handling tickets whose consuming application never reports completion

Authentication and a UI are future considerations, not prerequisites for this initial implementation.
