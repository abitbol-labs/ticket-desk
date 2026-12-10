# CLI guide

[Project overview](../README.md) | [Development](development.md) | [Testing](testing.md)

The Click CLI currently retrieves individual tickets through the HTTP API. It
uses an internal Python client; it does not access PostgreSQL directly or call MCP.
Listing and write commands are not implemented yet.

## Setup and usage

Install Python 3.14+ and uv, then run from the repository root:

```sh
uv sync
uv run ticket-desk --help
uv run ticket-desk get --help
uv run ticket-desk get 1
```

For retrieval, start the API/database and apply migrations using the
[Compose instructions](development.md#run-the-api-and-database-with-compose).
Replace `1` with an existing ticket ID. Help does not require a running API.
The current Dockerfile copies only the API component; run the CLI on the host.

`get TICKET_ID` accepts a required positive integer and prints indented JSON,
including the ticket's event history, to stdout. Click rejects zero, negative,
and noninteger values before settings or client construction.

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
| Successful retrieval or help | `0` | JSON or help on stdout |
| Missing or invalid argument | `2` | Click usage error on stderr |
| API 404 | `1` | `Error: Ticket <id> not found.` on stderr |
| Other unsuccessful HTTP status | `1` | API status code on stderr |
| Timeout | `1` | `Error: Ticket Desk API request timed out.` on stderr |
| Connection failure (`ConnectError`) | `1` | `Error: Could not reach the Ticket Desk API.` on stderr |

Handled retrieval failures leave stdout empty. Invalid configuration, other
transport failures (such as a connection lost during a read), and malformed JSON
are not yet translated into friendly Click errors.

## Implementation and next steps

`cli/main.py` owns argument parsing, settings loading, output, and user-facing
errors. `cli/client.py` exposes `TicketDeskClient(base_url, timeout)` and
`get_ticket(ticket_id)`, using a synchronous `httpx2.Client` per request. It raises
HTTP exceptions and returns decoded JSON without importing Click or API schemas.
`cli/config.py` owns configuration validation. The executable entry point is
`ticket_desk.cli.main:cli` in `pyproject.toml`.

Next: settings validation/environment-loading tests, configuration-template entries,
and project-wide validation, then ticket listing. Creation/lifecycle commands and
sharing the internal client with MCP are future work, not current capabilities.
