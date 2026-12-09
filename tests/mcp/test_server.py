from unittest.mock import patch

import httpx2
import pytest
from mcp.client import Client
from mcp.types import TextContent

from ticket_desk.mcp.config import Settings
from ticket_desk.mcp.server import create_server


@pytest.fixture
def mcp():
    return create_server(Settings(_env_file=None))  # pyright: ignore[reportCallIssue]


@pytest.mark.anyio
async def test_server_exposes_ticket_tools(mcp) -> None:
    """Tool discovery."""
    async with Client(mcp) as client:
        tools = await client.list_tools()

    tool_names = {tool.name for tool in tools.tools}

    assert tool_names == {"get_ticket", "list_tickets"}


@pytest.mark.anyio
async def test_get_ticket_returns_ticket_with_history(mcp) -> None:
    """Ticket retrieval with history."""
    expected_ticket = {
        "id": 11,
        "title": "Deploy application",
        "status": "open",
        "environment": "staging",
        "events": [
            {
                "event_type": "created",
                "actor": "system",
                "system_message": "Ticket created.",
            }
        ],
    }

    response = httpx2.Response(
        status_code=200,
        json=expected_ticket,
        request=httpx2.Request(
            "GET",
            "http://127.0.0.1:8000/tickets/11",
        ),
    )

    with patch("ticket_desk.mcp.server.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.return_value = response

        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_ticket",
                {"ticket_id": 11},
            )

        http_client.get.assert_called_once_with("/tickets/11")

    assert not result.is_error
    assert result.structured_content == expected_ticket


@pytest.mark.anyio
async def test_get_ticket_returns_error_when_ticket_not_found(mcp) -> None:
    response = httpx2.Response(
        status_code=404,
        json={"detail": "Ticket not found."},
        request=httpx2.Request(
            "GET",
            "http://127.0.0.1:8000/tickets/11",
        ),
    )

    with patch("ticket_desk.mcp.server.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.return_value = response

        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_ticket",
                {"ticket_id": 11},
            )

        http_client.get.assert_called_once_with("/tickets/11")

    assert result.is_error
    assert len(result.content) == 1
    assert isinstance(result.content[0], TextContent)
    assert "Ticket 11 not found." in result.content[0].text


@pytest.mark.anyio
async def test_get_ticket_returns_error_when_api_times_out(mcp) -> None:
    with patch("ticket_desk.mcp.server.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.side_effect = httpx2.ReadTimeout(
            "Simulated timeout",
        )

        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_ticket",
                {"ticket_id": 11},
            )

        http_client.get.assert_called_once_with("/tickets/11")

    assert result.is_error
    assert len(result.content) == 1
    assert isinstance(result.content[0], TextContent)
    assert "Ticket Desk API request timed out." in result.content[0].text


@pytest.mark.anyio
async def test_get_ticket_returns_error_when_api_is_unreachable(mcp) -> None:
    with patch("ticket_desk.mcp.server.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.side_effect = httpx2.ConnectError(
            "Simulated connection failure",
        )

        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_ticket",
                {"ticket_id": 11},
            )

        http_client.get.assert_called_once_with("/tickets/11")

    assert result.is_error
    assert len(result.content) == 1
    assert isinstance(result.content[0], TextContent)
    assert "Could not reach the Ticket Desk API." in result.content[0].text


@pytest.mark.anyio
async def test_get_ticket_returns_error_when_api_returns_500(mcp) -> None:
    response = httpx2.Response(
        status_code=500,
        json={"detail": "Internal Server Error"},
        request=httpx2.Request(
            "GET",
            "http://127.0.0.1:8000/tickets/11",
        ),
    )

    with patch("ticket_desk.mcp.server.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.return_value = response

        async with Client(mcp) as client:
            result = await client.call_tool(
                "get_ticket",
                {"ticket_id": 11},
            )

        http_client.get.assert_called_once_with("/tickets/11")

    assert result.is_error
    assert len(result.content) == 1
    assert isinstance(result.content[0], TextContent)
    assert "Ticket Desk API returned HTTP 500." in result.content[0].text


@pytest.mark.anyio
async def test_list_tickets_uses_default_pagination(mcp) -> None:
    expected_result = {
        "items": [
            {
                "id": 11,
                "title": "Deploy application",
                "status": "open",
                "environment": "staging",
            }
        ],
        "total": 1,
        "limit": 20,
        "offset": 0,
    }

    response = httpx2.Response(
        status_code=200,
        json=expected_result,
        request=httpx2.Request(
            "GET",
            "http://127.0.0.1:8000/tickets",
        ),
    )

    with patch("ticket_desk.mcp.server.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.return_value = response

        async with Client(mcp) as client:
            result = await client.call_tool(
                "list_tickets",
                {},
            )

        http_client.get.assert_called_once_with(
            "/tickets",
            params={"limit": 20, "offset": 0},
        )

    assert not result.is_error
    assert result.structured_content == expected_result


@pytest.mark.anyio
async def test_list_tickets_passes_filters_and_pagination(mcp) -> None:
    expected_result = {
        "items": [],
        "total": 3,
        "limit": 5,
        "offset": 10,
    }

    response = httpx2.Response(
        status_code=200,
        json=expected_result,
        request=httpx2.Request(
            "GET",
            "http://127.0.0.1:8000/tickets",
        ),
    )

    with patch("ticket_desk.mcp.server.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.return_value = response

        async with Client(mcp) as client:
            result = await client.call_tool(
                "list_tickets",
                {
                    "status": "open",
                    "environment": "staging",
                    "limit": 5,
                    "offset": 10,
                },
            )

        http_client.get.assert_called_once_with(
            "/tickets",
            params={
                "status": "open",
                "environment": "staging",
                "limit": 5,
                "offset": 10,
            },
        )

    assert not result.is_error
    assert result.structured_content == expected_result


@pytest.mark.anyio
async def test_list_tickets_preserves_empty_status(mcp) -> None:
    response = httpx2.Response(
        status_code=422,
        json={"detail": "Invalid status"},
        request=httpx2.Request(
            "GET",
            "http://127.0.0.1:8000/tickets",
        ),
    )

    with patch("ticket_desk.mcp.server.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.return_value = response

        async with Client(mcp) as client:
            result = await client.call_tool(
                "list_tickets",
                {"status": ""},
            )

        http_client.get.assert_called_once_with(
            "/tickets",
            params={"limit": 20, "offset": 0, "status": ""},
        )

    assert result.is_error
    assert len(result.content) == 1
    assert isinstance(result.content[0], TextContent)
    assert "Ticket Desk API returned HTTP 422." in result.content[0].text


@pytest.mark.anyio
async def test_list_tickets_preserves_delimiters_in_environment(mcp) -> None:
    response = httpx2.Response(
        status_code=422,
        json={"detail": "Invalid environment"},
        request=httpx2.Request(
            "GET",
            "http://127.0.0.1:8000/tickets",
        ),
    )

    with patch("ticket_desk.mcp.server.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.return_value = response

        async with Client(mcp) as client:
            result = await client.call_tool(
                "list_tickets",
                {"environment": "staging&limit=1"},
            )

        http_client.get.assert_called_once_with(
            "/tickets",
            params={
                "limit": 20,
                "offset": 0,
                "environment": "staging&limit=1",
            },
        )

    assert result.is_error
    assert len(result.content) == 1
    assert isinstance(result.content[0], TextContent)
    assert "Ticket Desk API returned HTTP 422." in result.content[0].text


@pytest.mark.anyio
async def test_list_tickets_returns_error_when_api_times_out(mcp) -> None:
    with patch("ticket_desk.mcp.server.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.side_effect = httpx2.ReadTimeout("Simulated timeout")

        async with Client(mcp) as client:
            result = await client.call_tool("list_tickets", {})

        http_client.get.assert_called_once_with(
            "/tickets",
            params={"limit": 20, "offset": 0},
        )

    assert result.is_error
    assert len(result.content) == 1
    assert isinstance(result.content[0], TextContent)
    assert "Ticket Desk API request timed out." in result.content[0].text


@pytest.mark.anyio
async def test_list_tickets_returns_error_when_api_is_unreachable(mcp) -> None:
    with patch("ticket_desk.mcp.server.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.side_effect = httpx2.ConnectError(
            "Simulated connection failure"
        )

        async with Client(mcp) as client:
            result = await client.call_tool("list_tickets", {})

        http_client.get.assert_called_once_with(
            "/tickets",
            params={"limit": 20, "offset": 0},
        )

    assert result.is_error
    assert len(result.content) == 1
    assert isinstance(result.content[0], TextContent)
    assert "Could not reach the Ticket Desk API." in result.content[0].text


@pytest.mark.anyio
async def test_list_tickets_returns_error_when_api_returns_500(mcp) -> None:
    response = httpx2.Response(
        status_code=500,
        json={"detail": "Internal Server Error"},
        request=httpx2.Request(
            "GET",
            "http://127.0.0.1:8000/tickets",
        ),
    )

    with patch("ticket_desk.mcp.server.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.return_value = response

        async with Client(mcp) as client:
            result = await client.call_tool("list_tickets", {})

        http_client.get.assert_called_once_with(
            "/tickets",
            params={"limit": 20, "offset": 0},
        )

    assert result.is_error
    assert len(result.content) == 1
    assert isinstance(result.content[0], TextContent)
    assert "Ticket Desk API returned HTTP 500." in result.content[0].text
