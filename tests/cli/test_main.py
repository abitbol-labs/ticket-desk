import json
from unittest.mock import patch

import httpx2
import pytest
from click.testing import CliRunner
from pydantic import AnyHttpUrl

from ticket_desk.cli.config import Settings
from ticket_desk.cli.main import cli


@pytest.fixture(autouse=True)
def cli_settings():
    settings = Settings(
        api_base_url=AnyHttpUrl("http://127.0.0.1:8001"),
        api_timeout=3.0,
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    with patch("ticket_desk.cli.main.Settings", return_value=settings):
        yield settings


def test_cli_help() -> None:
    runner = CliRunner()

    result = runner.invoke(cli, ["--help"])

    assert result.exit_code == 0
    assert "Interact with the Ticket Desk API." in result.output


def test_get_displays_ticket() -> None:
    expected_ticket = {"id": 1, "title": "Deploy application"}
    runner = CliRunner()

    with patch("ticket_desk.cli.main.TicketDeskClient") as client_class:
        client = client_class.return_value
        client.get_ticket.return_value = expected_ticket

        result = runner.invoke(cli, ["get", "1"])

        # test that TicketDeskClient is using mocked settings
        client_class.assert_called_once_with(
            base_url="http://127.0.0.1:8001/",
            timeout=3.0,
        )

        client.get_ticket.assert_called_once_with(1)

    assert result.exit_code == 0
    assert json.loads(result.output) == expected_ticket


def test_get_reports_missing_ticket() -> None:
    request = httpx2.Request("GET", "http://localhost:8000/tickets/1")
    response = httpx2.Response(404, request=request)
    error = httpx2.HTTPStatusError(
        "Ticket not found",
        request=request,
        response=response,
    )

    runner = CliRunner()

    with patch("ticket_desk.cli.main.TicketDeskClient") as client_class:
        client = client_class.return_value
        client.get_ticket.side_effect = error

        result = runner.invoke(cli, ["get", "1"])

        client.get_ticket.assert_called_once_with(1)

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Error: Ticket 1 not found.\n"


@pytest.mark.parametrize("code", [500, 501, 502, 503, 504])
def test_get_reports_api_error(code: int) -> None:
    request = httpx2.Request("GET", "http://localhost:8000/tickets/1")
    response = httpx2.Response(code, request=request)
    error = httpx2.HTTPStatusError(
        f"Encountered API status code error of {code}.",
        request=request,
        response=response,
    )

    runner = CliRunner()

    with patch("ticket_desk.cli.main.TicketDeskClient") as client_class:
        client = client_class.return_value
        client.get_ticket.side_effect = error

        result = runner.invoke(cli, ["get", "1"])

        client.get_ticket.assert_called_once_with(1)

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == f"Error: Ticket Desk API returned HTTP status of {code}.\n"


def test_get_reports_timeout() -> None:
    runner = CliRunner()

    with patch("ticket_desk.cli.main.TicketDeskClient") as client_class:
        client = client_class.return_value
        client.get_ticket.side_effect = httpx2.ReadTimeout("Simulated timeout")

        result = runner.invoke(cli, ["get", "1"])

        client.get_ticket.assert_called_once_with(1)

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Error: Ticket Desk API request timed out.\n"


def test_get_reports_connection_failure() -> None:
    runner = CliRunner()

    with patch("ticket_desk.cli.main.TicketDeskClient") as client_class:
        client = client_class.return_value
        client.get_ticket.side_effect = httpx2.ConnectError(
            "Simulated connection failure"
        )

        result = runner.invoke(cli, ["get", "1"])

        client.get_ticket.assert_called_once_with(1)

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Error: Could not reach the Ticket Desk API.\n"


@pytest.mark.parametrize("invalid_arg", ["-1", "0"])
def test_get_rejects_invalid_integer_for_ticket_id(invalid_arg: str) -> None:
    runner = CliRunner()

    with patch("ticket_desk.cli.main.TicketDeskClient") as client_class:
        result = runner.invoke(cli, ["get", "--", invalid_arg])
        client_class.assert_not_called()

    assert result.exit_code == 2
    assert result.stdout == ""
    assert (
        f"Error: Invalid value for 'TICKET_ID': {invalid_arg} is not in the range"
        in result.stderr
    )


@pytest.mark.parametrize("invalid_arg", ["2.5", "abc"])
def test_get_rejects_invalid_type_for_ticket_id(invalid_arg: str) -> None:
    runner = CliRunner()

    with patch("ticket_desk.cli.main.TicketDeskClient") as client_class:
        result = runner.invoke(cli, ["get", "--", invalid_arg])
        client_class.assert_not_called()

    assert result.exit_code == 2
    assert result.stdout == ""
    assert (
        f"Error: Invalid value for 'TICKET_ID': '{invalid_arg}' is not a valid integer range."
        in result.stderr
    )
