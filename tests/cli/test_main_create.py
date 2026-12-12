import json
from unittest.mock import patch

import httpx2
import pytest
from click.testing import CliRunner

from ticket_desk.cli.main import cli
from ticket_desk.types import TicketEnvironment


@pytest.fixture
def create_args() -> list[str]:
    return [
        "create",
        "--title",
        "Deploy application",
        "--environment",
        "production",
        "--actor",
        "Lior",
    ]


@pytest.mark.parametrize("description", [None, "Deployment details"])
@pytest.mark.parametrize("comment", [None, "Please review"])
@pytest.mark.parametrize("environment", ["production", "PRODUCTION"])
def test_create_displays_ticket(create_args, description, comment, environment) -> None:
    create_args[4] = environment
    for option, value in [("--description", description), ("--comment", comment)]:
        if value is not None:
            create_args.extend([option, value])
    expected = {"id": 11, "title": "Deploy application", "status": "open"}
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.create_ticket.return_value = expected
        result = CliRunner().invoke(cli, create_args)
        factory.assert_called_once_with(base_url="http://127.0.0.1:8001/", timeout=3.0)
        factory.return_value.create_ticket.assert_called_once_with(
            title="Deploy application",
            environment=TicketEnvironment.PRODUCTION,
            actor="Lior",
            description=description,
            comment=comment,
        )
    assert result.exit_code == 0
    assert result.stderr == ""
    assert json.loads(result.stdout) == expected


@pytest.mark.parametrize("option", ["--title", "--environment", "--actor"])
def test_create_requires_options(create_args, option) -> None:
    index = create_args.index(option)
    del create_args[index : index + 2]
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(cli, create_args)
        factory.assert_not_called()
    assert result.exit_code == 2
    assert result.stdout == ""
    assert f"Missing option '{option}'" in result.stderr


@pytest.mark.parametrize("option", ["--title", "--actor"])
@pytest.mark.parametrize("value", ["", "   ", "\t\n"])
def test_create_rejects_blank_required_strings(create_args, option, value) -> None:
    create_args[create_args.index(option) + 1] = value
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(cli, create_args)
        factory.assert_not_called()
    assert result.exit_code == 2
    assert result.stdout == ""
    assert f"Invalid value for '{option}'" in result.stderr
    assert "Must not be empty or whitespace-only." in result.stderr


def test_create_rejects_invalid_environment(create_args) -> None:
    create_args[4] = "invalid"
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(cli, create_args)
        factory.assert_not_called()
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "Invalid value for '--environment'" in result.stderr


@pytest.mark.parametrize("fields", [["title"], ["title", "actor"]])
def test_create_reports_validation_errors(create_args, fields) -> None:
    request = httpx2.Request("POST", "http://localhost:8001/tickets")
    message = "String should have at least 1 character"
    response = httpx2.Response(
        422,
        request=request,
        json={"detail": [{"loc": ["body", field], "msg": message} for field in fields]},
    )
    error = httpx2.HTTPStatusError(
        "Validation failed", request=request, response=response
    )
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.create_ticket.side_effect = error
        result = CliRunner().invoke(cli, create_args)
    assert result.exit_code == 1
    assert result.stdout == ""
    assert (
        result.stderr
        == "Error: " + "\n".join(f"{field}: {message}" for field in fields) + "\n"
    )


@pytest.mark.parametrize("status_code", [400, 404, 500, 503])
def test_create_reports_http_errors(create_args, status_code) -> None:
    request = httpx2.Request("POST", "http://localhost:8001/tickets")
    response = httpx2.Response(status_code, request=request)
    error = httpx2.HTTPStatusError("Request failed", request=request, response=response)
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.create_ticket.side_effect = error
        result = CliRunner().invoke(cli, create_args)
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
def test_create_reports_transport_errors(create_args, error, message) -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        factory.return_value.create_ticket.side_effect = error
        result = CliRunner().invoke(cli, create_args)
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == f"Error: {message}\n"


def test_create_help_does_not_construct_client() -> None:
    with patch("ticket_desk.cli.main.TicketDeskClient") as factory:
        result = CliRunner().invoke(cli, ["create", "--help"])
        factory.assert_not_called()
    assert result.exit_code == 0
    for option in ["--title", "--environment", "--actor", "--description", "--comment"]:
        assert option in result.stdout
