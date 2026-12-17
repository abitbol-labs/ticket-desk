# Ticket-Desk

Ticket-Desk is an experimental approval-workflow API for applications that need to request work, wait for a decision, and record the result. For example, an infrastructure deployer creates a ticket, waits for approval, performs the deployment, and closes the ticket with a success or failure outcome.

Ticket-Desk records decisions and history. The consuming application executes the work.

## Capabilities

- Create tickets with an immutable title, description, and required environment.
- Approve, reject, or cancel open tickets; close approved tickets with an outcome.
- Retrieve full event history, including actors, timestamps, and comments.
- List tickets with status/environment filters and pagination.
- Create, list, retrieve, approve, reject, cancel, and close tickets as JSON with the Click CLI. Closure records a required `success` or `failure` outcome.
- Read tickets through two MCP tools: `list_tickets` and `get_ticket`.
- Preserve ticket/history consistency through atomic writes and concurrency checks.

```text
open -> approved -> closed (success or failure)
open -> rejected
open -> cancelled
```

## Architecture

```text
Consuming application / approval caller -> HTTP API -> PostgreSQL
MCP client -> Ticket-Desk MCP server ------^
CLI -> internal HTTP client --------------^
```

Python 3.14+, FastAPI, synchronous SQLAlchemy/Psycopg, PostgreSQL, and Alembic. Dependencies are managed with uv; Docker Compose runs the API and database. The MCP component uses the official Python MCP SDK over Streamable HTTP and calls the existing API.

## Quick start

Install Docker with Compose and run these commands from the repository root. Examples use Bash.

If you do not already have a `.env` file, copy the template:

```sh
cp .env.example .env
```

Edit `.env` to choose nonempty values for `DB_PASSWORD`, `KEYCLOAK_DB_PASSWORD`,
and `KEYCLOAK_ADMIN_PASSWORD`, preserving any existing configuration. Then start
the services and apply migrations:

```sh
docker compose config --quiet
docker compose up -d --build
docker compose exec ticket-desk-api alembic upgrade head
```

Open [Swagger UI](http://127.0.0.1:8000/docs). Create a ticket with a title, actor, and environment such as `staging`; approve it, close it with an outcome, then retrieve its history. The [development guide](docs/development.md) includes curl examples, configuration, and troubleshooting commands.

Stop the stack with `docker compose down`. The named database volume retains tickets. `/health` checks API responsiveness, not database readiness; migrations must run before using ticket endpoints.

Compose also starts local Keycloak and its separate PostgreSQL database. Follow
the [Keycloak setup guide](docs/keycloak.md) to create the realm, test user,
clients, PKCE configuration, and API audience mapper. This setup is currently
manual on a fresh clone; API authentication and CLI login are not implemented yet.

### Try MCP

With Python 3.14+ and uv installed, keep the API running and start MCP in another terminal:

```sh
uv sync
uv run python -m ticket_desk.mcp.server
```

The endpoint is `http://127.0.0.1:8002/mcp`. See the [MCP guide](docs/mcp.md) for client registration and tool usage.

### Try the CLI

With the API running and dependencies installed:

```sh
uv run ticket-desk create --title "Deploy application" --environment staging --actor requester
uv run ticket-desk list --status open --environment staging --limit 20 --offset 0
uv run ticket-desk approve 1 --actor reviewer --comment "Ready to deploy"
# After completing the work:
uv run ticket-desk close 1 --actor deployer --outcome success --comment "Deployment completed"
uv run ticket-desk get 1
```

Replace `1` with the ID returned by creation or another existing ticket ID. See the [CLI guide](docs/cli.md) for
configuration, JSON output, and errors.

## Status

The planned CLI command set is complete: `create`, `list`, `get`, `approve`,
`reject`, `cancel`, and `close`. All 293 focused CLI tests pass. The next planned
CLI changes follow API authentication: Keycloak login, secure token storage,
and authenticated requests. These authentication features are not implemented yet.

The experimental v0.1 backend and basic read-only MCP implementation are complete. Automated tests cover API workflows, competing transitions, transaction rollback, MCP behavior, and CLI creation, listing, retrieval, approval, rejection, cancellation, and closure. See [testing and verification](docs/testing.md) for commands, dated results, and coverage limits.

There is no authentication: actor labels are supplied by callers and are not verified. MCP API connection settings are configurable; dedicated configuration tests and native Codex verification of the combined list-then-detail workflow remain open. This is a local integration project, not a production-ready service or a published release.

## Documentation

| Guide | Contents |
| --- | --- |
| [Requirements](docs/requirements.md) | Lifecycle, validation, behavior, and scope |
| [Design](docs/design.md) | Architecture, data model, API, and transaction guarantees |
| [Development](docs/development.md) | Setup, configuration, API examples, database operations, and migrations |
| [Keycloak setup](docs/keycloak.md) | Fresh-clone identity setup, realm and clients, PKCE, audience verification, persistence, and troubleshooting |
| [CLI](docs/cli.md) | Ticket creation, listing, retrieval, approval, rejection, cancellation, closure, configuration, output, and errors |
| [MCP](docs/mcp.md) | Tools, startup, client registration, limitations, and next steps |
| [Testing](docs/testing.md) | Validation commands, coverage, verification evidence, and known gaps |
| [Kubernetes](infrastructure/kubernetes/README.md) | Alternative Docker Desktop deployment walkthrough |
