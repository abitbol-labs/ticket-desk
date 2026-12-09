from typing import Any

import httpx2
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ticket_desk.mcp.config import Settings


def create_server(settings: Settings | None = None) -> MCPServer:
    if settings is None:
        settings = Settings()

    mcp = MCPServer("Ticket Desk")

    @mcp.tool()
    def list_tickets(
        status: str | None = None,
        environment: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> dict[str, Any]:
        """List tickets, newest first, without event history.

        Optionally filter by status and environment; both must match when supplied.
        Statuses: open, approved, rejected, cancelled, closed.
        Environments: local, development, staging, production.
        Limit defaults to 20 (1–100); offset defaults to 0 and must be nonnegative.

        Returns items, total matching count, limit, and offset.
        Use get_ticket to retrieve a ticket's full event history.
        """
        try:
            with httpx2.Client(
                base_url=str(settings.api_base_url),
                timeout=settings.api_timeout,
            ) as client:
                params: dict[str, str | int] = {
                    "limit": limit,
                    "offset": offset,
                }

                if status is not None:
                    params["status"] = status

                if environment is not None:
                    params["environment"] = environment

                response = client.get("/tickets", params=params)
                response.raise_for_status()
                return response.json()

        except httpx2.HTTPStatusError as exc:
            raise ToolError(
                f"Ticket Desk API returned HTTP {exc.response.status_code}."
            ) from exc

        except httpx2.TimeoutException as exc:
            raise ToolError("Ticket Desk API request timed out.") from exc

        except httpx2.RequestError as exc:
            raise ToolError("Could not reach the Ticket Desk API.") from exc

    @mcp.tool()
    def get_ticket(ticket_id: int) -> dict[str, Any]:
        """Retrieve a Ticket Desk Ticket by ID, including its full event history."""
        try:
            with httpx2.Client(
                base_url=str(settings.api_base_url),
                timeout=settings.api_timeout,
            ) as client:
                response = client.get(f"/tickets/{ticket_id}")
                response.raise_for_status()
                return response.json()

        except httpx2.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise ToolError(f"Ticket {ticket_id} not found.") from exc

            raise ToolError(
                f"Ticket Desk API returned HTTP {exc.response.status_code}."
            ) from exc

        except httpx2.TimeoutException as exc:
            raise ToolError("Ticket Desk API request timed out.") from exc

        except httpx2.RequestError as exc:
            raise ToolError("Could not reach the Ticket Desk API.") from exc

    return mcp


if __name__ == "__main__":
    # std input/output
    # mcp.run(transport="stdio")

    # HTTP
    mcp = create_server()
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8002,
    )
