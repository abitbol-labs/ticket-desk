# MCP guide

[Project overview](../README.md) | [Development](development.md) | [Testing](testing.md)

## Tools and startup

The experimental MCP component provides two read-only tools:

| Tool | Inputs | Result |
| --- | --- | --- |
| `get_ticket` | Required integer `ticket_id` | Ticket details with full event history |
| `list_tickets` | Optional `status`, `environment`, `limit=20`, `offset=0` | `items`, matching `total`, `limit`, `offset`; items omit history |

Listing uses the API's newest-first order and combines filters with AND. The API
validates status/environment values, limit 1-100, and nonnegative offset. Only
`None` filters are omitted; supplied values are encoded using the HTTP client's
`params` argument. Use `get_ticket` to inspect a listed ticket's history.

With dependencies installed (`uv sync`), start the API/database using the [Compose instructions](development.md#run-the-api-and-database-with-compose) and apply migrations. In a separate terminal at the repository
root, run:

```sh
uv run python -m ticket_desk.mcp.server
```

Keep this process running. The MCP endpoint is `http://127.0.0.1:8002/mcp`; the
server calls the API at `http://127.0.0.1:8000` with a 10-second HTTP client timeout.
The MCP listen address is fixed; the API URL and timeout have configurable defaults. Restart the MCP process
after code changes; there is no automatic reload. The active entry point uses
Streamable HTTP. Stdio was verified earlier, but is now only a commented startup
alternative, not a command-line transport option.

To register the endpoint with a locally installed Codex CLI:

```sh
codex mcp add ticket-desk --url http://127.0.0.1:8002/mcp
codex mcp get ticket-desk
```

If `codex` is not on PATH, invoke the executable by its full installation path,
or use the Codex extension's MCP server settings to add the same URL. For the
VS Code extension, check that the server is enabled, restart the extension after
registration, and start a new conversation if the tool catalog has not refreshed.
Registration alone does not prove the current conversation can call the tools.

Try: "List tickets using Ticket Desk, then retrieve the first ticket's history."
An MCP client must discover both tools and call them to verify the full workflow.

Expected HTTP failures become MCP tool errors: missing ticket, HTTP status code,
timeout, or inability to reach the API. The SDK may prefix these messages with
`Error executing tool <name>`. The server exposes no creation or lifecycle tools
and does not access PostgreSQL directly.

The current Dockerfile copies only the API component; Compose and Kubernetes do
not deploy the MCP server. Run MCP on the host for now. Authentication and shared
network deployment are not implemented.

On December 1, live Python MCP clients verified ticket retrieval, missing-ticket
handling, listing filters/pagination, invalid parameters, and the list-then-detail
workflow over Streamable HTTP against the running development API. Simulated
HTTP responses/failures separately verified `get_ticket` timeout, connection, and
HTTP 500 handling. Native Codex successfully called `get_ticket` once; subsequent
tool availability varied across session refreshes. The combined workflow has not
yet been verified through native Codex tools. These were ad hoc checks, not an
automated MCP suite; the November 30 backend results predate MCP. The December 8
automated coverage in [Testing](testing.md#mcp-tests) supplements these earlier live checks.

## API connection settings

`src/ticket_desk/mcp/config.py` loads the existing UTF-8 `.env` file from the
working directory with an `MCP_` prefix. Environment variables override the file.
Both MCP and API settings ignore unrelated dotenv entries so they can share it.

| Variable | Default | Validation |
| --- | --- | --- |
| `MCP_API_BASE_URL` | `http://127.0.0.1:8000` | HTTP or HTTPS URL |
| `MCP_API_TIMEOUT` | `10.0` seconds | Positive, finite number |

For example, set `MCP_API_BASE_URL=http://127.0.0.1:8001` to target the Kubernetes
port-forward. Restart MCP after changing settings. These optional entries have
not yet been added to `.env.example`.

`create_server(settings=None)` loads settings once when creating a server unless
explicit settings are supplied. Both registered tools use the selected URL and
timeout. Importing the server module does not create a server or load settings.
Tests now create a fresh server through a fixture with dotenv loading disabled;
process environment variables can still affect that fixture.

## Next steps

The initial CLI command set is complete, including all lifecycle actions; MCP
remains read-only. The next application phase is Keycloak authentication and
database-backed API authorization. MCP authentication must be designed separately
to preserve caller identity; it is not implemented. See the
[planned architecture](design.md#planned-authentication-architecture).

Finish configuration regression tests and environment isolation, update the
configuration template, and run full validation. The earlier Ruff findings have
been resolved.
Then verify native Codex discovery and
the list-then-detail workflow together. Creation and lifecycle tools are separate
extensions requiring defined action and approval boundaries.
