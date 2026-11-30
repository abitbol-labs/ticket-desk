import pytest
from psycopg.errors import CheckViolation
from sqlalchemy import Engine, inspect
from sqlalchemy.exc import IntegrityError

from ticket_desk.api.database import create_session_factory
from ticket_desk.api.tickets.models import (
    Ticket,
    TicketEnvironment,
    TicketOutcome,
    TicketStatus,
)


@pytest.mark.integration
def test_ticket_persists_with_defaults(
    db_engine: Engine,
) -> None:
    # Validate table exists
    inspector = inspect(db_engine)

    assert inspector.has_table("tickets")
    assert inspector.has_table("ticket_events")

    # Create session factory
    session_factory = create_session_factory(db_engine)

    # Create a Ticket in db
    with session_factory() as session:
        ticket = Ticket(
            title="Test ticket title",
            description="Test ticket description",
            environment=TicketEnvironment.LOCAL,
        )
        session.add(ticket)
        session.commit()

        ticket_id = ticket.id

    # Retrieve Ticket by id
    with session_factory() as session:
        saved_ticket = session.get(Ticket, ticket_id)

        assert saved_ticket is not None
        assert saved_ticket.title == "Test ticket title"
        assert saved_ticket.description == "Test ticket description"
        assert saved_ticket.environment == TicketEnvironment.LOCAL
        assert saved_ticket.status == "open"
        assert saved_ticket.outcome is None
        assert saved_ticket.created_at is not None
        assert saved_ticket.updated_at is not None


@pytest.mark.integration
def test_closed_ticket_requires_outcome(db_engine: Engine) -> None:
    session_factory = create_session_factory(db_engine)

    with session_factory() as session:
        ticket = Ticket(
            title="Invalid closed ticket",
            environment=TicketEnvironment.PRODUCTION,
            status=TicketStatus.CLOSED,
        )
        session.add(ticket)

        with pytest.raises(IntegrityError) as exc_info:
            session.commit()

        session.rollback()

        original_error = exc_info.value.orig

        assert isinstance(original_error, CheckViolation)
        assert original_error.diag.constraint_name == "ck_tickets_status_outcome"


@pytest.mark.integration
def test_open_ticket_rejects_non_null_outcome(db_engine: Engine) -> None:
    session_factory = create_session_factory(db_engine)

    with session_factory() as session:
        ticket = Ticket(
            title="Invalid opened ticket",
            environment=TicketEnvironment.LOCAL,
            status=TicketStatus.OPEN,
            outcome=TicketOutcome.SUCCESS,
        )
        session.add(ticket)

        with pytest.raises(IntegrityError) as exc_info:
            session.commit()

        session.rollback()

        original_error = exc_info.value.orig

        assert isinstance(original_error, CheckViolation)
        assert original_error.diag.constraint_name == "ck_tickets_status_outcome"


@pytest.mark.integration
@pytest.mark.parametrize(
    "valid_outcome", [TicketOutcome.SUCCESS, TicketOutcome.FAILURE]
)
def test_closed_ticket_persists_with_valid_outcome(
    db_engine: Engine, valid_outcome: TicketOutcome
) -> None:
    session_factory = create_session_factory(db_engine)

    with session_factory() as session:
        ticket = Ticket(
            title="Valid closed ticket",
            environment=TicketEnvironment.STAGING,
            status=TicketStatus.CLOSED,
            outcome=valid_outcome,
        )
        session.add(ticket)
        session.commit()

        ticket_id = ticket.id

    with session_factory() as session:
        saved_ticket = session.get(Ticket, ticket_id)

        assert saved_ticket is not None
        assert saved_ticket.status == TicketStatus.CLOSED
        assert saved_ticket.outcome == valid_outcome
