import json
from unittest.mock import patch

import httpx2
import pytest
from click.testing import CliRunner

from ticket_desk.cli.main import cli


@pytest.fixture
def cancel_args() -> list[str]:
    return ["cancel", "11", "--actor", "requester"]


@pytest.mark.parametrize("comment", [None, "Work no longer needed", "", "   "])
def test_cancel_displays_ticket(cancel_args, comment) -> None:
    if comment is not None:
        cancel_args.extend(["--comment", comment])
    expected = {"id": 11, "status": "cancelled", "outcome": None, "events": []}
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.cancel_ticket.return_value = expected
        result = CliRunner().invoke(cli, cancel_args)
        factory.assert_called_once_with(base_url="http://127.0.0.1:8001/", timeout=3.0)
        factory.return_value.cancel_ticket.assert_called_once_with(
            ticket_id=11, actor="requester", comment=comment
        )
    assert result.exit_code == 0
    assert result.stderr == ""
    assert json.loads(result.stdout) == expected


@pytest.mark.parametrize(
    "args, message",
    [
        (["cancel", "11"], "Missing option '--actor'"),
        (["cancel", "--actor", "requester"], "Missing argument 'TICKET_ID'"),
    ],
)
def test_cancel_requires_inputs(args, message) -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(cli, args)
        factory.assert_not_called()
    assert result.exit_code == 2
    assert result.stdout == ""
    assert message in result.stderr


@pytest.mark.parametrize("actor", ["", "   ", "\t\n"])
def test_cancel_rejects_blank_actor(cancel_args, actor) -> None:
    cancel_args[3] = actor
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(cli, cancel_args)
        factory.assert_not_called()
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "Invalid value for '--actor'" in result.stderr
    assert "Must not be empty or whitespace-only." in result.stderr


@pytest.mark.parametrize("ticket_id", ["0", "-1", "2.5", "abc"])
def test_cancel_rejects_invalid_ticket_id(ticket_id) -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(
            cli, ["cancel", "--actor", "requester", "--", ticket_id]
        )
        factory.assert_not_called()
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "Invalid value for 'TICKET_ID'" in result.stderr


@pytest.mark.parametrize(
    "status_code, body, message",
    [
        (404, None, "Ticket does not exist."),
        *[
            (
                409,
                {"detail": f"Cannot cancel ticket with status '{status}'."},
                f"Cannot cancel ticket with status '{status}'.",
            )
            for status in ["approved", "rejected", "cancelled", "closed"]
        ],
        *[
            (code, None, f"Ticket Desk API returned HTTP status of {code}.")
            for code in [400, 500, 503]
        ],
    ],
)
def test_cancel_reports_http_errors(cancel_args, status_code, body, message) -> None:
    request = httpx2.Request("POST", "http://localhost:8001/tickets/11/cancel")
    response = httpx2.Response(status_code, request=request, json=body)
    error = httpx2.HTTPStatusError("Request failed", request=request, response=response)
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.cancel_ticket.side_effect = error
        result = CliRunner().invoke(cli, cancel_args)
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == f"Error: {message}\n"


@pytest.mark.parametrize("fields", [["actor"], ["actor", "comment"]])
def test_cancel_reports_validation_errors(cancel_args, fields) -> None:
    request = httpx2.Request("POST", "http://localhost:8001/tickets/11/cancel")
    message = "String is too long"
    response = httpx2.Response(
        422,
        request=request,
        json={"detail": [{"loc": ["body", field], "msg": message} for field in fields]},
    )
    error = httpx2.HTTPStatusError(
        "Validation failed", request=request, response=response
    )
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.cancel_ticket.side_effect = error
        result = CliRunner().invoke(cli, cancel_args)
    assert result.exit_code == 1
    assert result.stdout == ""
    assert (
        result.stderr
        == "Error: " + "\n".join(f"{field}: {message}" for field in fields) + "\n"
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
def test_cancel_reports_transport_errors(cancel_args, error, message) -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.cancel_ticket.side_effect = error
        result = CliRunner().invoke(cli, cancel_args)
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == f"Error: {message}\n"


def test_cancel_help_does_not_construct_client() -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(cli, ["cancel", "--help"])
        factory.assert_not_called()
    assert result.exit_code == 0
    for option in ["TICKET_ID", "--actor", "--comment"]:
        assert option in result.stdout
