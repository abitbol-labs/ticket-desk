# ticket-desk

Ticket-desk is a small, standalone ticketing API for practicing backend engineering and integrating learning projects with an approval workflow. Other applications run alongside it, create tickets, wait for an approval decision, perform work, and report the result.

For example, an infrastructure deployer can create a ticket, poll until a separate caller approves or rejects it, execute an approved deployment, and close the ticket with a success or failure outcome.

## Project status

The FastAPI application exposes a tested `/health` endpoint. A Docker Compose configuration runs PostgreSQL for local development. The application currently runs locally and does not yet connect to the database. Ticket endpoints, database models, migrations, and database integration tests are still to be implemented. The requirements and design documents describe the intended initial version.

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

Before starting PostgreSQL, copy the configuration template if you do not already have a `.env` file:

```sh
cp .env.example .env
```

Edit `.env` and choose a local development password. Keep an existing `.env` rather than overwriting it. Git ignores `.env`; commit only the template, without real credentials. Compose reads these variables and passes the three PostgreSQL settings to the database container.

## Run and check the API

Start the development server:

```sh
uv run uvicorn ticket_desk.main:app --reload
```

In a second terminal, check the health endpoint:

```sh
curl -i http://127.0.0.1:8000/health
```

Expect HTTP `200` and this JSON body:

```json
{
  "title": "Ticket Desk Service",
  "version": "0.1.0",
  "status": "OK"
}
```

Interactive API documentation is available at <http://127.0.0.1:8000/docs>. Stop the server with `Ctrl+C`.

The current health endpoint checks that the API can respond; it does not check database connectivity. PostgreSQL is not needed to run this endpoint.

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
docker compose exec db psql -U ticket_desk -d ticket_desk -c 'SELECT 1;'
```

Expect a single row containing `1`. These commands run the database tools directly inside the container, without an extra shell or local environment-variable expansion. This query uses the container's local database connection and does not verify a connection from the application.

For a database client running on your computer, use host `127.0.0.1`, port `5432`, and the database name, username, and password from `.env`. No ticket tables exist until models and migrations are implemented.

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

## Tests and code checks

Run the current API test:

```sh
uv run pytest -q
```

The test creates the app through its factory and uses `TestClient`; neither a running Uvicorn server nor PostgreSQL is required. It checks the health response status and body. PostgreSQL integration tests and their disposable test environment are planned but not implemented.

Run lint, formatting validation, and type checks:

```sh
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src tests
```

To apply formatting, run `uv run ruff format src tests`.
