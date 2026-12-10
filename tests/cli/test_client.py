from unittest.mock import patch

import httpx2
import pytest

from ticket_desk.cli.client import TicketDeskClient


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
