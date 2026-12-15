import json
from unittest.mock import patch

import httpx2
import pytest
from click.testing import CliRunner

from ticket_desk.cli.main import cli


@pytest.fixture
def approve_args() -> list[str]:
    return ["approve", "11", "--actor", "Lior"]


@pytest.mark.parametrize("comment", [None, "Please proceed", "", "   "])
def test_approve_displays_ticket(approve_args, comment) -> None:
    if comment is not None:
        approve_args.extend(["--comment", comment])
    expected = {"id": 11, "status": "approved", "events": []}
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.approve_ticket.return_value = expected
        result = CliRunner().invoke(cli, approve_args)
        factory.assert_called_once_with(base_url="http://127.0.0.1:8001/", timeout=3.0)
        factory.return_value.approve_ticket.assert_called_once_with(
            ticket_id=11, actor="Lior", comment=comment
        )
    assert result.exit_code == 0
    assert result.stderr == ""
    assert json.loads(result.stdout) == expected


@pytest.mark.parametrize(
    "args, message",
    [
        (["approve", "11"], "Missing option '--actor'"),
        (["approve", "--actor", "Lior"], "Missing argument 'TICKET_ID'"),
    ],
)
def test_approve_requires_inputs(args, message) -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(cli, args)
        factory.assert_not_called()
    assert result.exit_code == 2
    assert result.stdout == ""
    assert message in result.stderr


@pytest.mark.parametrize("actor", ["", "   ", "\t\n"])
def test_approve_rejects_blank_actor(approve_args, actor) -> None:
    approve_args[3] = actor
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(cli, approve_args)
        factory.assert_not_called()
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "Invalid value for '--actor'" in result.stderr
    assert "Must not be empty or whitespace-only." in result.stderr


@pytest.mark.parametrize("ticket_id", ["0", "-1", "2.5", "abc"])
def test_approve_rejects_invalid_ticket_id(ticket_id) -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(
            cli, ["approve", "--actor", "Lior", "--", ticket_id]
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
                {"detail": f"Cannot approve ticket with status '{status}'."},
                f"Cannot approve ticket with status '{status}'.",
            )
            for status in ["approved", "rejected", "cancelled", "closed"]
        ],
        *[
            (code, None, f"Ticket Desk API returned HTTP status of {code}.")
            for code in [400, 500, 503]
        ],
    ],
)
def test_approve_reports_http_errors(approve_args, status_code, body, message) -> None:
    request = httpx2.Request("POST", "http://localhost:8001/tickets/11/approve")
    response = httpx2.Response(status_code, request=request, json=body)
    error = httpx2.HTTPStatusError("Request failed", request=request, response=response)
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.approve_ticket.side_effect = error
        result = CliRunner().invoke(cli, approve_args)
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == f"Error: {message}\n"


@pytest.mark.parametrize("fields", [["actor"], ["actor", "comment"]])
def test_approve_reports_validation_errors(approve_args, fields) -> None:
    request = httpx2.Request("POST", "http://localhost:8001/tickets/11/approve")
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
        factory.return_value.approve_ticket.side_effect = error
        result = CliRunner().invoke(cli, approve_args)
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
def test_approve_reports_transport_errors(approve_args, error, message) -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.approve_ticket.side_effect = error
        result = CliRunner().invoke(cli, approve_args)
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == f"Error: {message}\n"


def test_approve_help_does_not_construct_client() -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(cli, ["approve", "--help"])
        factory.assert_not_called()
    assert result.exit_code == 0
    for option in ["TICKET_ID", "--actor", "--comment"]:
        assert option in result.stdout
