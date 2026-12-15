from unittest.mock import patch

import httpx2
import pytest

from ticket_desk.cli.client import TicketDeskClient
from ticket_desk.types import TicketEnvironment, TicketStatus


@pytest.mark.parametrize("status", [None, *TicketStatus])
@pytest.mark.parametrize("environment", [None, *TicketEnvironment])
def test_list_tickets_encodes_filters(status, environment) -> None:
    expected = {
        "items": [{"id": 11, "status": "open"}],
        "total": 3,
        "limit": 1,
        "offset": 2,
    }
    requests = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, json=expected)

    http_client = httpx2.Client(
        base_url="http://localhost:8001", transport=httpx2.MockTransport(handle)
    )
    with patch(
        "ticket_desk.cli.client.httpx2.Client", return_value=http_client
    ) as factory:
        result = TicketDeskClient("http://localhost:8001", 3.0).list_tickets(
            status=status, environment=environment, limit=1, offset=2
        )
        factory.assert_called_once_with(base_url="http://localhost:8001", timeout=3.0)

    params = {"limit": "1", "offset": "2"}
    if status is not None:
        params["status"] = status.value
    if environment is not None:
        params["environment"] = environment.value
    assert result == expected
    assert len(requests) == 1
    assert requests[0].method == "GET"
    assert requests[0].url.path == "/tickets"
    assert dict(requests[0].url.params) == params


def test_list_tickets_omits_filters_and_returns_empty_result() -> None:
    expected = {"items": [], "total": 0, "limit": 20, "offset": 0}

    def handle(request: httpx2.Request) -> httpx2.Response:
        assert dict(request.url.params) == {"limit": "20", "offset": "0"}
        return httpx2.Response(200, json=expected)

    http_client = httpx2.Client(
        base_url="http://localhost:8001", transport=httpx2.MockTransport(handle)
    )
    with patch("ticket_desk.cli.client.httpx2.Client", return_value=http_client):
        assert (
            TicketDeskClient("http://localhost:8001", 3.0).list_tickets(
                limit=20, offset=0
            )
            == expected
        )


@pytest.mark.parametrize("status_code", [404, 422, 500, 503])
def test_list_tickets_propagates_http_error(status_code: int) -> None:
    response = httpx2.Response(
        status_code, request=httpx2.Request("GET", "http://localhost:8001/tickets")
    )
    with patch("ticket_desk.cli.client.httpx2.Client") as factory:
        factory.return_value.__enter__.return_value.get.return_value = response
        with pytest.raises(httpx2.HTTPStatusError) as exc_info:
            TicketDeskClient("http://localhost:8001", 3.0).list_tickets(
                limit=20, offset=0
            )
    assert exc_info.value.response is response


@pytest.mark.parametrize(
    "error", [httpx2.ReadTimeout("Timeout"), httpx2.ConnectError("Connection failed")]
)
def test_list_tickets_propagates_transport_error(error) -> None:
    with patch("ticket_desk.cli.client.httpx2.Client") as factory:
        factory.return_value.__enter__.return_value.get.side_effect = error
        with pytest.raises(type(error)) as exc_info:
            TicketDeskClient("http://localhost:8001", 3.0).list_tickets(
                limit=20, offset=0
            )
    assert exc_info.value is error
