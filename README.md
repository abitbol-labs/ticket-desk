# ticket-desk

Ticket-desk is a small, standalone ticketing API for practicing backend engineering and integrating learning projects with an approval workflow. Other applications run alongside it, create tickets, wait for an approval decision, perform work, and report the result.

For example, an infrastructure deployer can create a ticket, poll until a separate caller approves or rejects it, execute an approved deployment, and close the ticket with a success or failure outcome.

## Project status

The repository has been initialized with uv. The API, database integration, migrations, container configuration, and tests are not implemented yet. The documents below describe the agreed initial version, not currently available functionality.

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

## Running the application

Runtime instructions will be added when the API and container setup exist. The current scaffold does not run a ticketing service.
