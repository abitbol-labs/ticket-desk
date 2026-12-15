# Testing and verification

[Project overview](../README.md) | [Development](development.md) | [MCP guide](mcp.md)

Run commands from the repository root after `uv sync`. Historical results below
are dated evidence, not a claim that every later checkout has been reverified.

## MCP tests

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

## Backend tests and project validation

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

On Windows, `scripts\py_validate.cmd` checks lint, formatting, and types, then runs all tests, including integration tests requiring Docker. It does not modify source files and stops at the first failure. See [Scripts](../scripts/README.md) for its behavior.

## Backend verification and test design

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

### Container verification scope

The November 30 backend container verification used a separate Compose project with temporary database
storage and an ephemeral localhost API port. It covered fresh migrations to
`f72c8e90d1ac`, health metadata, Swagger/OpenAPI, creation and retrieval in all four
environments, approval and both closure outcomes, rejection/cancellation, unchanged
history on conflicts, filters/pagination, representative 404/422 responses, and
retained ticket/history responses after API restart. The verification containers
and network were removed afterward. This was scripted HTTP verification of the
current Dockerfile, not a Kubernetes deployment or a database-restart durability test.


## MCP configuration checkpoint, December 8

Following the server-factory refactor, all 13 existing MCP tests passed and mypy
passed across 27 files. Ruff reported import spacing in the server and formatting
in the server/configuration files; these findings remain pending at this checkpoint.
The full backend suite was not rerun for this refactor.

Ad hoc checks passed for settings defaults, HTTP URL validation, positive finite
timeouts, shared temporary dotenv loading by both API and MCP settings, and
process-environment precedence. These checks did not read the development `.env`.
Dedicated regression tests for those behaviors and assertions that custom settings
reach both tools' HTTP client constructors remain to be written. The server test
fixture disables dotenv loading but still needs process-environment isolation.


## CLI checkpoint, December 9

The focused CLI suite passed 17 tests; Ruff lint and formatting passed for all
eight CLI source/test files. Run it without Docker or a live API:

```sh
uv run pytest tests/cli -q
```

Client tests mock outbound HTTP and verify explicit URL/timeout forwarding,
retrieval with history, and propagation of HTTP 404. Command tests use CliRunner
and mock TicketDeskClient, covering help, JSON output, custom settings forwarding,
404, five server-error statuses, timeout, connection failure, and rejection of
nonpositive/noninteger IDs without constructing the client. An autouse fixture
patches command settings with explicit values and disables dotenv loading.
A settings test clears both CLI environment variables and disables dotenv loading
to verify the default URL and timeout.

The owner separately confirmed the installed entry point and retrieval of ticket
1 against the running API. Automated tests do not exercise live HTTP or packaging.
Dedicated settings validation, dotenv loading, and environment-precedence tests
remain pending. Full project validation, including mypy and PostgreSQL integration
tests, has not been rerun for the CLI checkpoint.

The earlier MCP formatting findings were resolved in commit a0fc39e and focused
Ruff checks passed December 9. MCP configuration tests, environment isolation,
configuration-template entries, and native Codex combined-workflow verification
remain outstanding while CLI work proceeds.


## CLI creation checkpoint, December 12, 2026

The focused CLI suite passed **55 tests** after adding creation coverage and
splitting command tests by operation. Ruff lint and formatting checks passed for
`tests/cli`. These checks did not rerun the full project suite, mypy, or live API
and PostgreSQL integration verification.

Run the complete CLI suite without Docker or a running API:

```sh
uv run pytest tests/cli -q
```

| File under `tests/cli/` | Coverage or role |
| --- | --- |
| `test_main.py` | Top-level CLI help |
| `test_main_get.py` | Retrieval output, settings forwarding, errors, and invalid IDs |
| `test_main_create.py` | Creation output, optional fields, case-insensitive environments, required/blank/invalid inputs, single/multiple 422 errors, other HTTP errors, timeouts, connection failures, and help |
| `test_client.py` | Retrieval and creation HTTP behavior, optional-field omission/inclusion, enum JSON serialization, and HTTP error propagation |
| `test_config.py` | Default CLI settings |
| `conftest.py` | Shared autouse command-settings fixture with explicit values and dotenv loading disabled |

The creation argument fixture stays in `test_main_create.py`. Creation client
success tests use a real HTTP client with `MockTransport` to check serialized
request bodies without network access. Command tests use `CliRunner` with a mocked
`TicketDeskClient`. Creation adds 38 parameterized cases to the previous 17 tests.
The settings-validation and environment-loading gaps from December 9 remain open.

## CLI approval checkpoint, December 15, 2026

The focused CLI suite passed **91 tests**, including 36 new approval cases.
The run used `.venv/Scripts/python.exe -m pytest tests/cli -q`; the equivalent
uv command is shown above. Ruff lint passed for both new test files, which were
formatted with Ruff. Full-project tests, mypy, and live API/PostgreSQL approval
verification were not rerun for this checkpoint.

| File under `tests/cli/` | Approval coverage |
| --- | --- |
| `test_client_approve.py` | POST URL and serialized payload, URL/timeout forwarding, returned JSON, omitted/nonblank/empty/whitespace comments, HTTP 404/409/422/500 propagation, and timeout/connection-error propagation |
| `test_main_approve.py` | JSON output, settings and argument forwarding, optional comments, required inputs, blank actors, invalid IDs, 404, conflicts for all non-open statuses, generic HTTP errors, single/multiple 422 validation errors, timeout/connection failures, and help without client construction |

Client success tests use a real `httpx2.Client` with `MockTransport`; command
tests use `CliRunner` with a mocked `TicketDeskClient` and shared settings fixture.
They verify CLI behavior without network access, not actual state transitions or
database persistence. Those guarantees remain covered by the API integration
tests. Dedicated CLI settings validation and environment-loading tests remain
pending.

## CLI listing checkpoint, December 15, 2026

The focused CLI suite passed **164 tests**, including 73 new listing cases.
Ruff lint/format checks passed for the CLI source, shared types, and CLI tests,
and focused mypy passed for 16 files. Whitespace checks passed. Full-project
tests and live API/PostgreSQL verification were not rerun for this checkpoint.

```sh
uv run pytest tests/cli -q
uv run ruff check src/ticket_desk/cli src/ticket_desk/types.py tests/cli
uv run ruff format --check src/ticket_desk/cli src/ticket_desk/types.py tests/cli
uv run mypy src/ticket_desk/cli src/ticket_desk/types.py tests/cli
```

| File under `tests/cli/` | Listing coverage |
| --- | --- |
| `test_client_list.py` | All status/environment combinations including omitted filters, encoded pagination, settings forwarding, JSON responses and empty results, HTTP errors, and timeout/connection-error propagation |
| `test_main_list.py` | Default and partial pagination, combined filters, case-insensitive choices, JSON envelopes, invalid options and pagination bounds, HTTP/transport errors, help, and command-to-HTTP default query regression |

Client tests use `MockTransport`; most command tests mock `TicketDeskClient`.
The default-query regression runs the real command and client together against
`MockTransport`, verifying that omitted pagination options send 20 and 0 rather
than empty values. Tests do not contact a running API or verify database filtering.
API integration coverage is documented separately above.

## CLI closure checkpoint, December 15, 2026

The focused CLI suite passed **221 tests**, including 57 new closure cases.
Ruff lint and formatting checks passed for the CLI source, shared types, and CLI
tests; focused mypy passed for 18 files, and whitespace checks passed. Use the
focused validation commands in the listing checkpoint above. Full-project tests
and live API/PostgreSQL verification were not rerun for this checkpoint.

| File under `tests/cli/` | Closure coverage |
| --- | --- |
| `test_client_close.py` | POST URL and serialized payload for both outcomes, omitted/nonblank/empty/whitespace comments, URL/timeout forwarding, returned JSON, HTTP error propagation, and timeout/connection-error propagation |
| `test_main_close.py` | Both outcomes in lowercase/uppercase, JSON output, settings/argument forwarding, comments, required inputs, invalid outcomes and IDs, blank actors, missing tickets, conflicts for every non-approved status, validation and other HTTP errors, transport failures, and help |

Client success tests use a real `httpx2.Client` with `MockTransport`; command tests
use `CliRunner` with a mocked `TicketDeskClient`. These tests verify serialization
and CLI behavior without network access. Actual transitions, persistence, and
unchanged history after conflicts remain the responsibility of API integration
tests; the mocked conflict cases do not reverify those database guarantees.

## CLI rejection checkpoint, December 15, 2026

The focused CLI suite passed **257 tests**, including 36 new rejection cases.
Ruff lint and formatting checks passed for CLI source, shared types, and CLI
tests; focused mypy passed for 20 files, and whitespace checks passed. Use the
focused validation commands in the listing checkpoint above. Full-project tests
and live API/PostgreSQL verification were not rerun for this checkpoint.

| File under `tests/cli/` | Rejection coverage |
| --- | --- |
| `test_client_reject.py` | POST URL/payload, omitted/nonblank/empty/whitespace comments, URL/timeout forwarding, returned JSON, HTTP error propagation, and timeout/connection-error propagation |
| `test_main_reject.py` | JSON output, settings/argument forwarding, comments, required inputs, blank actors, invalid IDs, missing tickets, conflicts for every non-open status, single/multiple validation errors, other HTTP errors, transport failures, and help |

Client success tests use `MockTransport`; command tests use `CliRunner` with a
mocked `TicketDeskClient`. They verify client/CLI behavior without network access.
API integration tests cover actual state transitions and persisted event history.

## CLI completion and cancellation checkpoint, December 15, 2026

The initial command set is complete: create, list, get, approve, reject, cancel,
and close. The focused CLI suite passed **293 tests**, including 36 new
cancellation cases. Ruff lint/format checks passed for CLI source, shared types,
and CLI tests; focused mypy passed for 22 files. Whitespace checks passed.

| File under `tests/cli/` | Cancellation coverage |
| --- | --- |
| `test_client_cancel.py` | POST URL/payload, omitted/nonblank/empty/whitespace comments, URL/timeout forwarding, returned JSON, HTTP error propagation, and timeout/connection-error propagation |
| `test_main_cancel.py` | JSON output, settings/argument forwarding, comments, required inputs, blank actors, invalid IDs, missing tickets, conflicts for every non-open status, single/multiple validation errors, other HTTP errors, transport failures, and help |

Client success tests use `MockTransport`; command tests mock `TicketDeskClient`.
They verify CLI behavior without a live API or database. Full-project tests and
live API/PostgreSQL verification were not rerun for this milestone. Dedicated CLI
settings validation, dotenv loading, and environment-precedence tests remain open.
Command completion does not imply those verification gaps are closed.

The next planned CLI development follows API authentication. It will require
coverage for login/logout, token storage and refresh, expired sessions, and
authenticated requests, alongside API permission and self-approval tests.
