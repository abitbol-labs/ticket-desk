# Development guide

[Project overview](../README.md) | [MCP guide](mcp.md) | [Testing](testing.md)

Run all commands from the repository root. Shell examples use Bash unless stated otherwise.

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

Edit `.env` and choose local values for `DB_PASSWORD`, `KEYCLOAK_DB_PASSWORD`,
and `KEYCLOAK_ADMIN_PASSWORD`. Keep an existing `.env` rather than overwriting
it. Git ignores `.env`; commit only the template, without real credentials.
Compose passes credentials to their corresponding services. The app receives
its host and port explicitly from Compose; `.env` is excluded from the image.
Follow the [Keycloak setup guide](keycloak.md) for realm and client configuration.
Keycloak configuration does not yet enable authentication in the API or CLI.

### Database settings

`Settings` in `src/ticket_desk/api/config.py` reads environment variables and the UTF-8 `.env` file in the working directory. Environment variables take precedence over the file. Unrelated dotenv entries are ignored, allowing the API and [MCP settings](mcp.md#api-connection-settings) to share the file.

| Variable | Requirement | Local example |
| --- | --- | --- |
| `DB_HOST` | Required | `127.0.0.1` |
| `DB_PORT` | Integer from 1 to 65535; defaults to 5432 | `5432` |
| `DB_USER` | Required | `ticket_desk` |
| `DB_PASSWORD` | Required | Your local password |
| `DB_NAME` | Required | `ticket_desk` |

Host, user, and database names are trimmed and must not be empty or whitespace-only. The password must be present, but its value is preserved exactly; empty and whitespace-only passwords currently pass application settings validation. PostgreSQL has its own authentication and initialization requirements, so choose a nonempty local development password.

Compose maps `DB_USER`, `DB_PASSWORD`, and `DB_NAME` to the image's `POSTGRES_*` initialization variables. The current host port mapping is fixed at `127.0.0.1:5432`; changing `DB_PORT` alone does not change that mapping. The application container uses `DB_HOST=ticket-desk-db` and `DB_PORT=5432` on the Compose network. These override the host-oriented settings in `.env`.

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
docker compose exec ticket-desk-api alembic upgrade head
docker compose exec ticket-desk-api alembic current
docker compose ps
```

Compose builds `ticket-desk-api` from the Dockerfile and waits for the `ticket-desk-db` health check before starting it. Migrations are explicit; neither startup nor the database health check creates application tables. The app has no Compose health check, so an `Up` status only confirms its process is running.

Check the API and open its interactive Swagger UI:

```sh
curl -i http://127.0.0.1:8000/health
```

Visit <http://127.0.0.1:8000/docs> to create, fetch, approve, and close a ticket. Use separate open tickets to try rejection and cancellation. The UI supports manual requests without Postman. `/health` checks the API response, not database connectivity or migration state.

View logs or rebuild after code changes:

```sh
docker compose logs -f ticket-desk-api
docker compose up -d --build ticket-desk-api
```

The API package, shared `ticket_desk/types.py`, package metadata/lockfile, README, and Alembic files are copied into the image; there is no bind mount or live reload. The Dockerfile uses `python:3.14-slim`, installs uv through pip, and runs `uv sync --locked --no-dev`. `.dockerignore` excludes local environments, secrets, Git data, caches, and `.tmp` context. Host-side uv and development dependencies are needed for local development/testing, not for running this Compose setup.

Stop and remove the containers without deleting development tickets:

```sh
docker compose down
```

The named `pgdata` volume retains existing records. Automated tests use a separate disposable database on port 5433; manual requests here use the development database on port 5432.

## Run on Docker Desktop Kubernetes (alternative)

The manifests under `infrastructure/kubernetes/` run one API replica and one PostgreSQL instance, with internal Services and a 1 GiB persistent volume claim. Follow the [step-by-step walkthrough](../infrastructure/kubernetes/README.md) to create the database Secret, build the local API image, apply the resources, and run Alembic.

Local access uses `kubectl --context docker-desktop port-forward service/ticket-desk-api 8001:8000`; open <http://localhost:8001/docs> while it runs. Substitute port 8001 in the API examples below. This deployment has its own database storage, separate from Compose and the disposable test database. Kubernetes does not read the local `.env` or Compose configuration.

The local workflow was manually verified on November 28, 2026. Persistence across database Pod replacement remains untested. This setup has no readiness/liveness probes or automatic migrations; it remains experimental. See [stop, resume, and removal instructions](../infrastructure/kubernetes/README.md#stop-resume-or-remove-the-environment) for pausing workloads, preserving database storage, or deliberately deleting it.

## Run the API locally (alternative)

Stop the Compose app first if it is running, because both modes use host port 8000:

```sh
docker compose stop ticket-desk-api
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
docker compose up -d ticket-desk-db
```

Inspect the container and its startup logs:

```sh
docker compose ps
docker compose logs --tail 50 ticket-desk-db
```

Check whether PostgreSQL is accepting connections. These examples use the username and database name from `.env.example`; replace them if your `.env` uses different values:

```sh
docker compose exec ticket-desk-db pg_isready -U ticket_desk -d ticket_desk
```

Expect an `accepting connections` message. If initialization is still in progress, check the logs and retry. This is a readiness check, not a password-authentication test.

Run a simple SQL query inside the container:

```sh
docker compose exec ticket-desk-db psql -U ticket_desk -d ticket_desk -c "SELECT 1;"
```

Expect a single row containing `1`. These commands run the database tools directly inside the container, without an extra shell or local environment-variable expansion. This query uses the container's local database connection and does not verify a connection from the application.

For a database client running on your computer, use host `127.0.0.1`, port `5432`, and the database name, username, and password from `.env`. Apply the migrations below to create the ticket tables.

Stop the database while keeping its container and data:

```sh
docker compose stop ticket-desk-db
```

To remove the Compose containers and network while preserving the named database volume:

```sh
docker compose down
```

Run `docker compose up -d ticket-desk-db` to start it again. The `pgdata` named volume preserves development data across container recreation. Adding `--volumes` to `down` deletes that data; do not use it for a normal shutdown.

PostgreSQL initialization variables only create the user, password, and database when storage is empty. Changing `.env` afterward does not update an existing database account or rename the database.

## Database migrations

Run commands from the repository root with PostgreSQL running. Alembic's online configuration uses the same `Settings` and engine factory as the application, so environment variables override `.env`. Verify that these settings select the intended database.

For the Compose app, use `docker compose exec ticket-desk-api alembic upgrade head` and `docker compose exec ticket-desk-api alembic current`. For host-side development, apply committed migrations and inspect the revision with:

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

## CLI development

The CLI package lives in `src/ticket_desk/cli/` and its tests in `tests/cli/`.
Run `uv sync` after changing the console entry point in `pyproject.toml`.
The `create` command posts ticket fields to the API; `get` retrieves a ticket by ID.
The `list` command accepts optional status/environment filters, limit 1–100
(default 20), and a nonnegative offset (default 0), returning one JSON page.
The `approve TICKET_ID --actor NAME [--comment TEXT]` command posts an approval
through the same internal client and prints the updated ticket with history.
The `close TICKET_ID --actor NAME --outcome success|failure [--comment TEXT]`
command records completed work on an approved ticket and prints its full history.
The `reject TICKET_ID --actor NAME [--comment TEXT]` command records rejection
of an open ticket and prints the updated ticket with history.
The `cancel TICKET_ID --actor NAME [--comment TEXT]` command withdraws an open
ticket and prints its history. The API does not yet enforce caller ownership.
Run `uv run pytest tests/cli -q` without Docker or a running API. Command tests are
split into `test_main_get.py`, `test_main_create.py`, `test_main_approve.py`,
`test_main_list.py`, `test_main_close.py`, `test_main_reject.py`, and
`test_main_cancel.py`; top-level help remains in
`test_main.py`, and `conftest.py` supplies shared settings. `test_client.py` covers
retrieval/creation HTTP requests, `test_client_approve.py` covers approval HTTP
requests and error propagation, and `test_client_list.py` covers list query
serialization and error propagation. `test_client_close.py` covers closure
payloads for both outcomes, optional comments, and error propagation.
`test_client_reject.py` covers rejection payloads, comments, and error propagation.
`test_client_cancel.py` covers cancellation payloads, comments, and error propagation.
`test_config.py` covers configuration defaults.
See the [CLI guide](cli.md) for commands and settings.

The initial command implementation is complete. The next planned CLI changes
follow API authentication and authorization: login/logout, token storage and
refresh, authenticated requests, and replacing caller-supplied actor labels.
See the [planned architecture](design.md#planned-authentication-architecture).
Keycloak setup instructions will be added when that infrastructure is implemented;
the current stack and CLI still operate without authentication.

## Validation

See [Testing](testing.md) for test commands, database isolation, coverage, and verification evidence.
