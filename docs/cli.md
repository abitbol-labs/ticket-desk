# CLI guide

[Project overview](../README.md) | [Development](development.md) | [Testing](testing.md)

The Click CLI creates, lists, retrieves, approves, rejects, cancels, and closes tickets through the HTTP API. It
uses an internal Python client; it does not access PostgreSQL directly or call MCP.
The planned command set is complete: `create`, `list`, `get`, `approve`, `reject`,
`cancel`, and `close`. Authentication integration is the next planned CLI milestone.

## Setup and usage

Install Python 3.14+ and uv, then run from the repository root:

```sh
uv sync
uv run ticket-desk --help
uv run ticket-desk get --help
uv run ticket-desk get 1
```

For ticket commands, start the API/database and apply migrations using the
[Compose instructions](development.md#run-the-api-and-database-with-compose).
Replace `1` with an existing ticket ID. Help does not require a running API.
The current Dockerfile copies only the API component; run the CLI on the host.

`get TICKET_ID` accepts a required positive integer and prints indented JSON,
including the ticket's event history, to stdout. Click rejects zero, negative,
and noninteger values before settings or client construction.

## Listing tickets

```sh
uv run ticket-desk list
uv run ticket-desk list --status open --environment staging
uv run ticket-desk list --status APPROVED --limit 10 --offset 10
uv run ticket-desk list --help
```

| Option | Default | Accepted values |
| --- | --- | --- |
| `--status` | No filter | `open`, `approved`, `rejected`, `cancelled`, `closed`; case-insensitive |
| `--environment` | No filter | `local`, `development`, `staging`, `production`; case-insensitive |
| `--limit` | `20` | Integer from 1 through 100 |
| `--offset` | `0` | Nonnegative integer |

The command sends one `GET /tickets` request. Supplied filters are combined with
AND and sent in lowercase; omitted filters are left out of the query. Invalid
choices and pagination values are rejected locally before client construction.

Output is the API's pagination envelope as indented JSON: `items`, `total`,
`limit`, and `offset`. Items are ordered newest first and exclude event history;
use `get TICKET_ID` for history. `total` counts all matching tickets before
pagination. The command fetches one page, without automatically fetching more.

An empty result is successful (exit code `0`), for example:

```json
{"items": [], "total": 0, "limit": 20, "offset": 0}
```

An offset beyond the last item can also produce an empty page with a nonzero
`total`. Increase `--offset` by `--limit` to request the next page. New tickets
or status changes between requests can shift page contents.

## Creating a ticket

```sh
uv run ticket-desk create --title "Deploy application" --environment production --actor requester
uv run ticket-desk create --title "Deploy application" --environment staging --actor requester --description "Deploy version 2" --comment "Please review"
```

| Option | Required | Behavior |
| --- | --- | --- |
| `--title` | Yes | Empty or whitespace-only values are rejected locally; API trims and limits to 200 characters |
| `--environment` | Yes | `local`, `development`, `staging`, or `production`, case-insensitive in the CLI |
| `--actor` | Yes | Empty or whitespace-only values are rejected locally; API trims and limits to 100 characters |
| `--description` | No | API limits to 2,000 characters |
| `--comment` | No | API limits to 1,000 characters and normalizes blank comments to null |

The command sends one `POST /tickets` request and prints the returned ticket,
including its creation event, as indented JSON. Omitted optional fields are left
out of the request. Environment values are sent in lowercase. Each successful
invocation creates a new ticket; actor labels are caller-supplied and unverified.

The API remains authoritative for field validation. Standard HTTP 422 validation
responses are displayed with the field name and reason, one error per line:

```text
Error: title: String should have at most 200 characters
```

## Approving a ticket

```sh
uv run ticket-desk approve --help
uv run ticket-desk approve 1 --actor reviewer --comment "Ready to deploy"
```

Replace `1` with the ID of an open ticket. `TICKET_ID` must be a positive integer;
`--actor` is required and cannot be empty or whitespace-only. `--comment` is
optional. The API trims the actor and limits it to 100 characters; comments are
limited to 1,000 characters, with blank comments normalized to null.

The command sends one `POST /tickets/{id}/approve` request containing the actor
and, when supplied, the comment. It prints the updated ticket and full event
history as indented JSON. Approval changes an open ticket to `approved` and adds
an approval event; it does not execute the requested work. Actor labels remain
caller-supplied and unverified.

Only open tickets can be approved. Repeating approval or approving a ticket in
another status reports the API's conflict message, for example:

```text
Error: Cannot approve ticket with status 'approved'.
```

Missing tickets report `Error: Ticket does not exist.` Standard HTTP 422
responses display field names and validation reasons, as for creation.

## Rejecting a ticket

```sh
uv run ticket-desk reject 2 --actor reviewer --comment "Requirements not met"
uv run ticket-desk reject --help
```

Replace `2` with an open ticket's ID. Rejection is an alternative to approval;
an already approved ticket cannot be rejected. `TICKET_ID` must be a positive
integer, `--actor` is required and cannot be blank, and `--comment` is optional.
The API trims the actor and limits it to 100 characters. Comments are limited to
1,000 characters, with blank comments normalized to null.

The command sends one `POST /tickets/{id}/reject` request containing actor and
any supplied comment. It prints the updated ticket and full history as indented
JSON. The API changes `open` to terminal status `rejected`, adds a rejection
event, and leaves outcome null. Rejection records a decision, not failed work.

Missing tickets report `Error: Ticket does not exist.` Repeated rejection or
rejection from any other non-open status displays the API's HTTP 409 detail,
such as `Error: Cannot reject ticket with status 'approved'.` Standard HTTP 422
responses display field-level validation messages.

## Cancelling a ticket

```sh
uv run ticket-desk cancel 3 --actor requester --comment "Work no longer needed"
uv run ticket-desk cancel --help
```

Replace `3` with an open ticket's ID. `TICKET_ID` must be a positive integer,
`--actor` is required and cannot be blank, and `--comment` is optional. The API
trims the actor and limits it to 100 characters; comments are limited to 1,000
characters, with blank comments normalized to null.

The command sends one `POST /tickets/{id}/cancel` request with actor and any
supplied comment. It prints the updated ticket and full history as indented JSON.
The API changes `open` to terminal status `cancelled`, records a cancellation
event, and leaves outcome null. Cancellation cannot stop external work or cancel
an already approved ticket. The current API does not verify ticket ownership.

Missing tickets report `Error: Ticket does not exist.` Repeated cancellation or
any other non-open status reports the API's HTTP 409 conflict detail, such as
`Error: Cannot cancel ticket with status 'approved'.` Standard HTTP 422 responses
display field-level validation messages.

## Closing a ticket

After the requested work finishes, close its approved ticket with the result:

```sh
uv run ticket-desk close 1 --actor deployer --outcome success --comment "Deployment completed"
```

For work that failed, use `--outcome failure` instead. These are alternative
outcomes for a single closure, not successive actions on the same ticket.

| Input | Required | Behavior |
| --- | --- | --- |
| `TICKET_ID` | Yes | Positive integer |
| `--actor` | Yes | Empty or whitespace-only values are rejected locally; API trims and limits to 100 characters |
| `--outcome` | Yes | `success` or `failure`, case-insensitive; sent in lowercase |
| `--comment` | No | API limits to 1,000 characters and normalizes blank comments to null |

The command sends one `POST /tickets/{id}/close` request with actor, outcome,
and the comment when supplied. It prints the updated ticket and full history as
indented JSON. The API changes `approved` to `closed` and records the outcome on
both the ticket and closure event. The command records the result; it does not
execute or verify the work. Actor labels remain unverified.

Only approved tickets can be closed. Closing an open, rejected, cancelled, or
already closed ticket reports the API's HTTP 409 conflict detail, for example:

```text
Error: Cannot close ticket with status 'open'.
```

Missing tickets report `Error: Ticket does not exist.` HTTP 422 responses display
field-level validation messages. Use `uv run ticket-desk close --help` for help
without a running API.

## Actor labels in examples

Examples use `requester`, `reviewer`, and `deployer` to show the participants in
the workflow. These are illustrative labels, not configured users or enforced
roles. Replace them with an appropriate person or service label for your usage.
The current API accepts caller-supplied actor text without verifying identity.
Changing the label does not grant permissions or enforce separation of duties.

## Configuration

The command loads CLI settings when invoked, not when its module is imported.
Settings read the UTF-8 `.env` file in the working directory; environment variables
take precedence. Unrelated entries are ignored so API, MCP, and CLI settings can
share the file. No database credentials are required by the CLI.

| Variable | Default | Validation |
| --- | --- | --- |
| `CLI_API_BASE_URL` | `http://127.0.0.1:8000` | HTTP or HTTPS URL |
| `CLI_API_TIMEOUT` | `5.0` seconds | Positive, finite number |

Optional `.env` entries:

```dotenv
CLI_API_BASE_URL=http://127.0.0.1:8000
CLI_API_TIMEOUT=5.0
```

These entries are not yet included in `.env.example`. Use port `8001` for the
local Kubernetes port-forward. The URL is converted to a string before passing
it to the HTTP client; Pydantic may normalize it with a trailing slash.

## Results and errors

| Situation | Exit code | Output |
| --- | --- | --- |
| Successful creation, listing (including empty results), retrieval, approval, rejection, cancellation, closure, or help | `0` | JSON or help on stdout |
| Missing or invalid argument/option | `2` | Click usage error on stderr |
| Retrieval API 404 | `1` | `Error: Ticket <id> not found.` on stderr |
| Approval, rejection, cancellation, or closure API 404 | `1` | `Error: Ticket does not exist.` on stderr |
| Approval, rejection, cancellation, or closure API 409 | `1` | API conflict detail on stderr |
| Creation, approval, rejection, cancellation, or closure API 422 | `1` | Field-level validation messages on stderr |
| Listing unsuccessful HTTP status, including 404/422 | `1` | API status code on stderr |
| Other unsuccessful HTTP status | `1` | API status code on stderr |
| Timeout | `1` | `Error: Ticket Desk API request timed out.` on stderr |
| Connection failure (`ConnectError`) | `1` | `Error: Could not reach the Ticket Desk API.` on stderr |

Handled command failures leave stdout empty. Invalid configuration, other
transport failures (such as a connection lost during a read), and malformed JSON
are not yet translated into friendly Click errors.

## Implementation and next steps

`cli/main.py` owns argument parsing, settings loading, output, and user-facing
errors. `cli/client.py` exposes `TicketDeskClient(base_url, timeout)` and
`get_ticket(ticket_id)`,
`list_tickets(limit, offset, status=None, environment=None)`,
`create_ticket(title, environment, actor, description=None, comment=None)`,
`approve_ticket(ticket_id, actor, comment=None)`,
`reject_ticket(ticket_id, actor, comment=None)`,
`cancel_ticket(ticket_id, actor, comment=None)`, and
`close_ticket(ticket_id, actor, outcome, comment=None)`, using a synchronous `httpx2.Client` per request. It raises
HTTP exceptions and returns decoded JSON without importing Click or API schemas.
`cli/config.py` owns configuration validation. `ticket_desk/types.py` defines the
`TicketEnvironment`, `TicketStatus`, and `TicketOutcome` enums used by the CLI and client; the API currently retains
its own enum definitions. Pagination defaults belong to the CLI command; direct
client callers must supply `limit` and `offset`. The executable entry point is
`ticket_desk.cli.main:cli` in `pyproject.toml`.

The initial CLI implementation is complete. The next planned CLI work follows
API authentication: `login`/`logout`, secure token storage through the operating
system credential store, token refresh, and authenticated HTTP requests. Actor
identity will come from the authenticated user rather than caller-supplied text.
These features are planned, not available commands or current behavior.

Settings validation/environment-loading tests, configuration-template entries,
and full-project/live verification remain documented follow-up items, separate
from command completion. Sharing the internal client with MCP is also deferred.
