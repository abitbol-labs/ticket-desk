import json

import click
import httpx2

from ticket_desk.cli.client import TicketDeskClient
from ticket_desk.cli.config import Settings
from ticket_desk.types import TicketEnvironment, TicketOutcome, TicketStatus


def validate_non_empty(ctx, param, value):
    if value.strip() == "":
        raise click.BadParameter("Must not be empty or whitespace-only.")
    return value


@click.group()
def cli() -> None:
    """Interact with the Ticket Desk API."""


# -------------------------------------------------------------------
# Command: get
# -------------------------------------------------------------------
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


# -------------------------------------------------------------------
# Command: list
# -------------------------------------------------------------------
@cli.command()
@click.option(
    "--status",
    required=False,
    type=click.Choice(TicketStatus, case_sensitive=False),
)
@click.option(
    "--environment",
    required=False,
    type=click.Choice(TicketEnvironment, case_sensitive=False),
)
@click.option(
    "--limit",
    required=False,
    type=click.IntRange(min=1, max=100),
    default=20,
)
@click.option(
    "--offset",
    required=False,
    type=click.IntRange(min=0),
    default=0,
)
def list(
    status: TicketStatus | None,
    environment: TicketEnvironment | None,
    limit: int,
    offset: int,
) -> None:
    """List tickets."""
    settings = Settings()

    client = TicketDeskClient(
        base_url=str(settings.api_base_url),
        timeout=settings.api_timeout,
    )

    try:
        response = client.list_tickets(
            status=status,
            environment=environment,
            limit=limit,
            offset=offset,
        )

    except httpx2.HTTPStatusError as exc:
        raise click.ClickException(
            f"Ticket Desk API returned HTTP status of {exc.response.status_code}."
        ) from exc

    except httpx2.TimeoutException as exc:
        raise click.ClickException("Ticket Desk API request timed out.") from exc

    except httpx2.ConnectError as exc:
        raise click.ClickException("Could not reach the Ticket Desk API.") from exc

    click.echo(json.dumps(response, indent=2))


# -------------------------------------------------------------------
# Command: create
# -------------------------------------------------------------------
@cli.command()
@click.option(
    "--title",
    required=True,
    type=str,
    callback=validate_non_empty,
)
@click.option(
    "--environment",
    required=True,
    type=click.Choice(TicketEnvironment, case_sensitive=False),
)
@click.option(
    "--actor",
    required=True,
    type=str,
    callback=validate_non_empty,
)
@click.option(
    "--description",
    required=False,
    type=str,
)
@click.option(
    "--comment",
    required=False,
    type=str,
)
def create(
    title: str,
    environment: TicketEnvironment,
    actor: str,
    description: str | None,
    comment: str | None,
) -> None:
    """Create a ticket."""
    settings = Settings()

    client = TicketDeskClient(
        base_url=str(settings.api_base_url),
        timeout=settings.api_timeout,
    )

    try:
        response = client.create_ticket(
            title=title,
            environment=environment,
            actor=actor,
            description=description,
            comment=comment,
        )

    except httpx2.HTTPStatusError as exc:
        if exc.response.status_code == 422:
            errors = exc.response.json()["detail"]
            messages = []

            for error in errors:
                field = ".".join(str(part) for part in error["loc"][1:])
                messages.append(f"{field}: {error['msg']}")

            raise click.ClickException("\n".join(messages)) from exc

        raise click.ClickException(
            f"Ticket Desk API returned HTTP status of {exc.response.status_code}."
        ) from exc

    except httpx2.TimeoutException as exc:
        raise click.ClickException("Ticket Desk API request timed out.") from exc

    except httpx2.ConnectError as exc:
        raise click.ClickException("Could not reach the Ticket Desk API.") from exc

    click.echo(json.dumps(response, indent=2))


# -------------------------------------------------------------------
# Command: approve
# -------------------------------------------------------------------
@cli.command()
@click.argument("ticket_id", type=click.IntRange(min=1))
@click.option(
    "--actor",
    required=True,
    type=str,
    callback=validate_non_empty,
)
@click.option(
    "--comment",
    required=False,
    type=str,
)
def approve(
    ticket_id: int,
    actor: str,
    comment: str | None = None,
) -> None:
    """Approve a ticket."""
    settings = Settings()

    client = TicketDeskClient(
        base_url=str(settings.api_base_url),
        timeout=settings.api_timeout,
    )

    try:
        response = client.approve_ticket(
            ticket_id=ticket_id,
            actor=actor,
            comment=comment,
        )

    except httpx2.HTTPStatusError as exc:
        if exc.response.status_code == 409:
            message = exc.response.json()["detail"]
            raise click.ClickException(message) from exc

        if exc.response.status_code == 404:
            raise click.ClickException("Ticket does not exist.") from exc

        if exc.response.status_code == 422:
            errors = exc.response.json()["detail"]
            messages = []

            for error in errors:
                field = ".".join(str(part) for part in error["loc"][1:])
                messages.append(f"{field}: {error['msg']}")

            raise click.ClickException("\n".join(messages)) from exc

        raise click.ClickException(
            f"Ticket Desk API returned HTTP status of {exc.response.status_code}."
        ) from exc

    except httpx2.TimeoutException as exc:
        raise click.ClickException("Ticket Desk API request timed out.") from exc

    except httpx2.ConnectError as exc:
        raise click.ClickException("Could not reach the Ticket Desk API.") from exc

    click.echo(json.dumps(response, indent=2))


# -------------------------------------------------------------------
# Command: close
# -------------------------------------------------------------------
@cli.command()
@click.argument("ticket_id", type=click.IntRange(min=1))
@click.option(
    "--actor",
    required=True,
    type=str,
    callback=validate_non_empty,
)
@click.option(
    "--outcome",
    required=True,
    type=click.Choice(TicketOutcome, case_sensitive=False),
)
@click.option(
    "--comment",
    required=False,
    type=str,
)
def close(
    ticket_id: int,
    actor: str,
    outcome: TicketOutcome,
    comment: str | None = None,
) -> None:
    """Close a ticket."""
    settings = Settings()

    client = TicketDeskClient(
        base_url=str(settings.api_base_url),
        timeout=settings.api_timeout,
    )

    try:
        response = client.close_ticket(
            ticket_id=ticket_id,
            actor=actor,
            outcome=outcome,
            comment=comment,
        )

    except httpx2.HTTPStatusError as exc:
        if exc.response.status_code == 409:
            message = exc.response.json()["detail"]
            raise click.ClickException(message) from exc

        if exc.response.status_code == 404:
            raise click.ClickException("Ticket does not exist.") from exc

        if exc.response.status_code == 422:
            errors = exc.response.json()["detail"]
            messages = []

            for error in errors:
                field = ".".join(str(part) for part in error["loc"][1:])
                messages.append(f"{field}: {error['msg']}")

            raise click.ClickException("\n".join(messages)) from exc

        raise click.ClickException(
            f"Ticket Desk API returned HTTP status of {exc.response.status_code}."
        ) from exc

    except httpx2.TimeoutException as exc:
        raise click.ClickException("Ticket Desk API request timed out.") from exc

    except httpx2.ConnectError as exc:
        raise click.ClickException("Could not reach the Ticket Desk API.") from exc

    click.echo(json.dumps(response, indent=2))


# -------------------------------------------------------------------
# Command: reject
# -------------------------------------------------------------------
@cli.command()
@click.argument("ticket_id", type=click.IntRange(min=1))
@click.option(
    "--actor",
    required=True,
    type=str,
    callback=validate_non_empty,
)
@click.option(
    "--comment",
    required=False,
    type=str,
)
def reject(
    ticket_id: int,
    actor: str,
    comment: str | None = None,
) -> None:
    """Reject a ticket."""
    settings = Settings()

    client = TicketDeskClient(
        base_url=str(settings.api_base_url),
        timeout=settings.api_timeout,
    )

    try:
        response = client.reject_ticket(
            ticket_id=ticket_id,
            actor=actor,
            comment=comment,
        )

    except httpx2.HTTPStatusError as exc:
        if exc.response.status_code == 409:
            message = exc.response.json()["detail"]
            raise click.ClickException(message) from exc

        if exc.response.status_code == 404:
            raise click.ClickException("Ticket does not exist.") from exc

        if exc.response.status_code == 422:
            errors = exc.response.json()["detail"]
            messages = []

            for error in errors:
                field = ".".join(str(part) for part in error["loc"][1:])
                messages.append(f"{field}: {error['msg']}")

            raise click.ClickException("\n".join(messages)) from exc

        raise click.ClickException(
            f"Ticket Desk API returned HTTP status of {exc.response.status_code}."
        ) from exc

    except httpx2.TimeoutException as exc:
        raise click.ClickException("Ticket Desk API request timed out.") from exc

    except httpx2.ConnectError as exc:
        raise click.ClickException("Could not reach the Ticket Desk API.") from exc

    click.echo(json.dumps(response, indent=2))


# -------------------------------------------------------------------
# Command: cancel
# -------------------------------------------------------------------
@cli.command()
@click.argument("ticket_id", type=click.IntRange(min=1))
@click.option(
    "--actor",
    required=True,
    type=str,
    callback=validate_non_empty,
)
@click.option(
    "--comment",
    required=False,
    type=str,
)
def cancel(
    ticket_id: int,
    actor: str,
    comment: str | None = None,
) -> None:
    """Cancel a ticket."""
    settings = Settings()

    client = TicketDeskClient(
        base_url=str(settings.api_base_url),
        timeout=settings.api_timeout,
    )

    try:
        response = client.cancel_ticket(
            ticket_id=ticket_id,
            actor=actor,
            comment=comment,
        )

    except httpx2.HTTPStatusError as exc:
        if exc.response.status_code == 409:
            message = exc.response.json()["detail"]
            raise click.ClickException(message) from exc

        if exc.response.status_code == 404:
            raise click.ClickException("Ticket does not exist.") from exc

        if exc.response.status_code == 422:
            errors = exc.response.json()["detail"]
            messages = []

            for error in errors:
                field = ".".join(str(part) for part in error["loc"][1:])
                messages.append(f"{field}: {error['msg']}")

            raise click.ClickException("\n".join(messages)) from exc

        raise click.ClickException(
            f"Ticket Desk API returned HTTP status of {exc.response.status_code}."
        ) from exc

    except httpx2.TimeoutException as exc:
        raise click.ClickException("Ticket Desk API request timed out.") from exc

    except httpx2.ConnectError as exc:
        raise click.ClickException("Could not reach the Ticket Desk API.") from exc

    click.echo(json.dumps(response, indent=2))
