import json

import click
import httpx2

from ticket_desk.cli.client import TicketDeskClient
from ticket_desk.cli.config import Settings


@click.group()
def cli() -> None:
    """Interact with the Ticket Desk API."""


@cli.command()
@click.argument("ticket_id", type=click.IntRange(min=1))
def get(ticket_id: int) -> None:
    """Get a ticket by ID."""
    settings = Settings()

    client = TicketDeskClient(
        base_url=str(settings.api_base_url),
        timeout=settings.api_timeout,
    )

    try:
        response = client.get_ticket(ticket_id)

    except httpx2.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise click.ClickException(f"Ticket {ticket_id} not found.") from exc

        raise click.ClickException(
            f"Ticket Desk API returned HTTP status of {exc.response.status_code}."
        ) from exc

    except httpx2.TimeoutException as exc:
        raise click.ClickException("Ticket Desk API request timed out.") from exc

    except httpx2.ConnectError as exc:
        raise click.ClickException("Could not reach the Ticket Desk API.") from exc

    click.echo(json.dumps(response, indent=2))
