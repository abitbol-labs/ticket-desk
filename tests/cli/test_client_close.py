import json
from unittest.mock import patch

import httpx2
import pytest

from ticket_desk.cli.client import TicketDeskClient
from ticket_desk.types import TicketOutcome


@pytest.mark.parametrize("outcome", list(TicketOutcome))
@pytest.mark.parametrize("comment", [None, "Work completed", "", "   "])
def test_close_ticket_posts_payload(
    comment: str | None, outcome: TicketOutcome
) -> None:
    payload = {"actor": "Lior", "outcome": outcome.value}
    if comment is not None:
        payload["comment"] = comment
    expected = {"id": 11, "status": "closed", "events": [payload]}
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
        result = TicketDeskClient("http://localhost:8001", 3.0).close_ticket(
            11, "Lior", outcome=outcome, comment=comment
        )
        factory.assert_called_once_with(base_url="http://localhost:8001", timeout=3.0)

    assert result == expected
    assert len(requests) == 1
    assert requests[0].method == "POST"
    assert str(requests[0].url) == "http://localhost:8001/tickets/11/close"
    assert json.loads(requests[0].content) == payload


@pytest.mark.parametrize("status_code", [404, 409, 422, 500])
def test_close_ticket_propagates_http_error(status_code: int) -> None:
    response = httpx2.Response(
        status_code,
        request=httpx2.Request("POST", "http://localhost:8001/tickets/11/close"),
    )
    with patch("ticket_desk.cli.client.httpx2.Client") as factory:
        factory.return_value.__enter__.return_value.post.return_value = response
        with pytest.raises(httpx2.HTTPStatusError) as exc_info:
            TicketDeskClient("http://localhost:8001", 3.0).close_ticket(
                11, "Lior", TicketOutcome.SUCCESS
            )
    assert exc_info.value.response is response


@pytest.mark.parametrize(
    "error", [httpx2.ReadTimeout("Timeout"), httpx2.ConnectError("Connection failed")]
)
def test_close_ticket_propagates_transport_error(error) -> None:
    with patch("ticket_desk.cli.client.httpx2.Client") as factory:
        factory.return_value.__enter__.return_value.post.side_effect = error
        with pytest.raises(type(error)) as exc_info:
            TicketDeskClient("http://localhost:8001", 3.0).close_ticket(
                11, "Lior", TicketOutcome.SUCCESS
            )
    assert exc_info.value is error
