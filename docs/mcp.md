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
These addresses and the timeout are currently hardcoded. Restart the MCP process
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

## Next steps

Make API connection settings configurable, then verify native Codex discovery and
the list-then-detail workflow together. Creation and lifecycle tools are separate
extensions requiring defined action and approval boundaries.
