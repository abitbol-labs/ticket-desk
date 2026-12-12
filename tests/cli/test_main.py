from click.testing import CliRunner

from ticket_desk.cli.main import cli


def test_cli_help() -> None:
    runner = CliRunner()

    result = runner.invoke(cli, ["--help"])

    assert result.exit_code == 0
    assert "Interact with the Ticket Desk API." in result.output
