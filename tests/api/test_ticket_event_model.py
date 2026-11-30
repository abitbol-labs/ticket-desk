import pytest
from psycopg.errors import CheckViolation
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError

from ticket_desk.api.database import create_session_factory
from ticket_desk.api.tickets.models import (
    Ticket,
    TicketEnvironment,
    TicketEvent,
    TicketEventType,
    TicketOutcome,
    TicketStatus,
)


@pytest.mark.integration
def test_ticket_persists_with_creation_event(
    db_engine: Engine,
) -> None:
    session_factory = create_session_factory(db_engine)

    # create a ticket
    with session_factory() as session:
        ticket = Ticket(
            title="Test ticket",
            description="Test ticket description",
            environment=TicketEnvironment.LOCAL,
        )

        # create a ticket event
        ticket_event = TicketEvent(
            actor="test-client",
            event_type=TicketEventType.CREATED,
            system_message="Ticket created.",
        )

        # associate ticket event with ticket
        ticket.events.append(ticket_event)

        # execute against db
        session.add(ticket)
        session.commit()

        ticket_id = ticket.id

    # fetch ticket to validate
    with session_factory() as session:
        saved_ticket = session.get(Ticket, ticket_id)

        assert saved_ticket is not None
        assert saved_ticket.title == "Test ticket"
        assert saved_ticket.description == "Test ticket description"
        assert saved_ticket.environment == TicketEnvironment.LOCAL
        assert saved_ticket.outcome is None
        assert saved_ticket.created_at is not None
        assert saved_ticket.updated_at is not None

        assert len(saved_ticket.events) == 1

        saved_event = saved_ticket.events[0]
        assert saved_event.ticket_id == saved_ticket.id
        assert saved_event.ticket is saved_ticket
        assert saved_event.outcome is None
        assert saved_event.comment is None
        assert saved_event.actor == "test-client"
        assert saved_event.event_type == TicketEventType.CREATED
        assert saved_event.system_message == "Ticket created."
        assert saved_event.created_at is not None


@pytest.mark.integration
def test_closed_event_requires_outcome(db_engine: Engine) -> None:
    session_factory = create_session_factory(db_engine)

    with session_factory() as session:
        ticket = Ticket(
            title="Valid closed ticket",
            environment=TicketEnvironment.DEVELOPMENT,
            status=TicketStatus.CLOSED,
            outcome=TicketOutcome.SUCCESS,
        )

        ticket_event = TicketEvent(
            actor="test-actor",
            system_message="Ticket closed.",
            event_type=TicketEventType.CLOSED,
        )

        ticket.events.append(ticket_event)

        session.add(ticket)

        with pytest.raises(IntegrityError) as exc_info:
            session.commit()

        session.rollback()

        original_error = exc_info.value.orig

        assert isinstance(original_error, CheckViolation)
        assert original_error.diag.constraint_name == "ck_tickets_event_type_outcome"


@pytest.mark.integration
def test_non_closed_event_rejects_outcome(db_engine: Engine) -> None:
    session_factory = create_session_factory(db_engine)

    with session_factory() as session:
        ticket = Ticket(
            title="Valid open ticket",
            environment=TicketEnvironment.STAGING,
            status=TicketStatus.OPEN,
        )

        ticket_event = TicketEvent(
            actor="test-actor",
            system_message="Ticket created.",
            event_type=TicketEventType.CREATED,
            outcome=TicketOutcome.SUCCESS,
        )

        ticket.events.append(ticket_event)

        session.add(ticket)

        with pytest.raises(IntegrityError) as exc_info:
            session.commit()

        session.rollback()

        original_error = exc_info.value.orig

        assert isinstance(original_error, CheckViolation)
        assert original_error.diag.constraint_name == "ck_tickets_event_type_outcome"


@pytest.mark.integration
@pytest.mark.parametrize("outcome", [TicketOutcome.SUCCESS, TicketOutcome.FAILURE])
def test_closed_event_persists_with_valid_outcome(
    db_engine: Engine, outcome: TicketOutcome
) -> None:
    session_factory = create_session_factory(db_engine)

    with session_factory() as session:
        ticket = Ticket(
            title="Completed ticket",
            environment=TicketEnvironment.PRODUCTION,
            status=TicketStatus.CLOSED,
            outcome=outcome,
        )
        event = TicketEvent(
            actor="test-client",
            event_type=TicketEventType.CLOSED,
            outcome=outcome,
            system_message=f"Ticket closed with outcome: {outcome.value}.",
        )
        ticket.events.append(event)
        session.add(ticket)
        session.commit()
        event_id = event.id
        ticket_id = ticket.id

    with session_factory() as session:
        saved_event = session.get(TicketEvent, event_id)

        assert saved_event is not None
        assert saved_event.event_type == TicketEventType.CLOSED
        assert saved_event.outcome == outcome
        assert saved_event.ticket_id == ticket_id
