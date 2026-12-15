import json
from unittest.mock import patch

import httpx2
import pytest
from click.testing import CliRunner

from ticket_desk.cli.main import cli
from ticket_desk.types import TicketEnvironment, TicketStatus


@pytest.mark.parametrize("items", [[], [{"id": 11, "status": "open"}]])
def test_list_displays_envelope_with_defaults(items) -> None:
    expected = {"items": items, "total": len(items), "limit": 20, "offset": 0}
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.list_tickets.return_value = expected
        result = CliRunner().invoke(cli, ["list"])
        factory.assert_called_once_with(base_url="http://127.0.0.1:8001/", timeout=3.0)
        factory.return_value.list_tickets.assert_called_once_with(
            status=None, environment=None, limit=20, offset=0
        )
    assert result.exit_code == 0
    assert result.stderr == ""
    assert json.loads(result.stdout) == expected


@pytest.mark.parametrize(
    "option, value, expected_value",
    [
        *[("--status", status.value.upper(), status) for status in TicketStatus],
        *[("--environment", env.value.upper(), env) for env in TicketEnvironment],
    ],
)
def test_list_converts_filter_choices(option, value, expected_value) -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.list_tickets.return_value = {"items": [], "total": 0}
        result = CliRunner().invoke(cli, ["list", option, value])
        kwargs = {"status": None, "environment": None, "limit": 20, "offset": 0}
        kwargs[option.removeprefix("--")] = expected_value
        factory.return_value.list_tickets.assert_called_once_with(**kwargs)
    assert result.exit_code == 0
    assert result.stderr == ""


def test_list_combines_filters_and_pagination() -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.list_tickets.return_value = {"items": [], "total": 0}
        result = CliRunner().invoke(
            cli,
            [
                "list",
                "--status",
                "open",
                "--environment",
                "staging",
                "--limit",
                "100",
                "--offset",
                "200",
            ],
        )
        factory.return_value.list_tickets.assert_called_once_with(
            status=TicketStatus.OPEN,
            environment=TicketEnvironment.STAGING,
            limit=100,
            offset=200,
        )
    assert result.exit_code == 0
    assert result.stderr == ""


@pytest.mark.parametrize(
    "args, limit, offset",
    [
        (["--limit", "1"], 1, 0),
        (["--offset", "0"], 20, 0),
        (["--offset", "10"], 20, 10),
    ],
)
def test_list_accepts_partial_pagination(args, limit, offset) -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.list_tickets.return_value = {"items": [], "total": 0}
        result = CliRunner().invoke(cli, ["list", *args])
        factory.return_value.list_tickets.assert_called_once_with(
            status=None, environment=None, limit=limit, offset=offset
        )
    assert result.exit_code == 0


@pytest.mark.parametrize(
    "option, value",
    [
        ("--status", "invalid"),
        ("--status", ""),
        ("--environment", "invalid"),
        ("--environment", ""),
        ("--limit", "0"),
        ("--limit", "-1"),
        ("--limit", "101"),
        ("--limit", "2.5"),
        ("--limit", "abc"),
        ("--offset", "-1"),
        ("--offset", "2.5"),
        ("--offset", "abc"),
    ],
)
def test_list_rejects_invalid_options(option, value) -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(cli, ["list", option, value])
        factory.assert_not_called()
    assert result.exit_code == 2
    assert result.stdout == ""
    assert f"Invalid value for '{option}'" in result.stderr


@pytest.mark.parametrize("status_code", [400, 404, 422, 500, 503])
def test_list_reports_http_errors(status_code) -> None:
    request = httpx2.Request("GET", "http://localhost:8001/tickets")
    response = httpx2.Response(status_code, request=request)
    error = httpx2.HTTPStatusError("Request failed", request=request, response=response)
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.list_tickets.side_effect = error
        result = CliRunner().invoke(cli, ["list"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert (
        result.stderr
        == f"Error: Ticket Desk API returned HTTP status of {status_code}.\n"
    )


@pytest.mark.parametrize(
    "error, message",
    [
        (httpx2.ReadTimeout("Timeout"), "Ticket Desk API request timed out."),
        (
            httpx2.ConnectError("Connection failed"),
            "Could not reach the Ticket Desk API.",
        ),
    ],
)
def test_list_reports_transport_errors(error, message) -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.list_tickets.side_effect = error
        result = CliRunner().invoke(cli, ["list"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == f"Error: {message}\n"


def test_list_help_does_not_construct_client() -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(cli, ["list", "--help"])
        factory.assert_not_called()
    assert result.exit_code == 0
    for option in ["--status", "--environment", "--limit", "--offset"]:
        assert option in result.stdout


def test_list_defaults_reach_http_request() -> None:
    expected = {"items": [], "total": 0, "limit": 20, "offset": 0}
    requests = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, json=expected)

    http_client = httpx2.Client(
        base_url="http://127.0.0.1:8001", transport=httpx2.MockTransport(handle)
    )
    with patch("ticket_desk.cli.client.httpx2.Client", return_value=http_client):
        result = CliRunner().invoke(cli, ["list"])
    assert result.exit_code == 0
    assert len(requests) == 1
    assert dict(requests[0].url.params) == {"limit": "20", "offset": "0"}
    assert json.loads(result.stdout) == expected
