import json
from unittest.mock import patch

import httpx2
import pytest

from ticket_desk.cli.client import TicketDeskClient
from ticket_desk.types import TicketEnvironment


@pytest.mark.parametrize("description", [None, "Deployment details", ""])
@pytest.mark.parametrize("comment", [None, "Requested by operations", ""])
def test_create_ticket_posts_payload(
    description: str | None, comment: str | None
) -> None:
    expected_payload = {
        "title": "Deploy application",
        "environment": "production",
        "actor": "Lior",
    }
    if description is not None:
        expected_payload["description"] = description
    if comment is not None:
        expected_payload["comment"] = comment
    expected_ticket = {"id": 11, "status": "open", **expected_payload}
    requests = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(201, json=expected_ticket)

    # Exercise real JSON serialization without contacting a running API.
    http_client = httpx2.Client(
        base_url="http://localhost:8001", transport=httpx2.MockTransport(handle)
    )
    with patch(
        "ticket_desk.cli.client.httpx2.Client", return_value=http_client
    ) as factory:
        result = TicketDeskClient("http://localhost:8001", 3.0).create_ticket(
            "Deploy application",
            TicketEnvironment.PRODUCTION,
            "Lior",
            description=description,
            comment=comment,
        )
        factory.assert_called_once_with(base_url="http://localhost:8001", timeout=3.0)

    assert result == expected_ticket
    assert len(requests) == 1
    assert requests[0].method == "POST"
    assert requests[0].url.path == "/tickets"
    assert json.loads(requests[0].content) == expected_payload


@pytest.mark.parametrize("status_code", [422, 500])
def test_create_ticket_propagates_http_error(status_code: int) -> None:
    response = httpx2.Response(
        status_code, request=httpx2.Request("POST", "http://localhost:8001/tickets")
    )
    with patch("ticket_desk.cli.client.httpx2.Client") as factory:
        factory.return_value.__enter__.return_value.post.return_value = response
        with pytest.raises(httpx2.HTTPStatusError) as exc_info:
            TicketDeskClient("http://localhost:8001", 3.0).create_ticket(
                "Deploy application", TicketEnvironment.PRODUCTION, "Lior"
            )
    assert exc_info.value.response is response


def test_get_ticket_gets_ticket() -> None:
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
            "http://localhost:8001/tickets/11",
        ),
    )

    with patch("ticket_desk.cli.client.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.return_value = response

        client = TicketDeskClient(
            base_url="http://localhost:8001",
            timeout=3.0,
        )

        result = client.get_ticket(11)

        client_class.assert_called_once_with(
            base_url="http://localhost:8001",
            timeout=3.0,
        )

        http_client.get.assert_called_once_with("/tickets/11")

    assert result == expected_ticket


def test_get_tickets_raises_when_ticket_not_found() -> None:
    response = httpx2.Response(
        status_code=404,
        json={"detail": "Ticket not found"},
        request=httpx2.Request(
            "GET",
            "http://localhost:8001/tickets/11",
        ),
    )

    with patch("ticket_desk.cli.client.httpx2.Client") as client_class:
        http_client = client_class.return_value.__enter__.return_value
        http_client.get.return_value = response

        client = TicketDeskClient(
            base_url="http://localhost:8001",
            timeout=3.0,
        )

        with pytest.raises(httpx2.HTTPStatusError) as exc_info:
            client.get_ticket(11)

        client_class.assert_called_once_with(
            base_url="http://localhost:8001",
            timeout=3.0,
        )

        http_client.get.assert_called_once_with("/tickets/11")

    assert exc_info.value.response.status_code == 404
