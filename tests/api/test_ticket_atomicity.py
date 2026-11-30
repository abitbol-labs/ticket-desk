"""A real PostgreSQL event-insert error must roll back the entire write."""

from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, event, select
from sqlalchemy.exc import DataError
from sqlalchemy.orm import Mapper

from ticket_desk.api.database import create_session_factory
from ticket_desk.api.tickets.models import (
    Ticket,
    TicketEvent,
    TicketOutcome,
    TicketStatus,
)
from ticket_desk.api.tickets.schemas import TicketDetail, TicketRead

pytestmark = pytest.mark.integration


@contextmanager
def fail_event_insert() -> Iterator[list[TicketRead]]:
    """Observe the pending ticket write, then cause a database length violation."""
    pending_tickets: list[TicketRead] = []

    def corrupt_event(
        mapper: Mapper[TicketEvent], connection: Connection, target: TicketEvent
    ) -> None:
        # This uses the request's own transaction: the ticket INSERT/UPDATE has
        # reached PostgreSQL before we fail the history INSERT.
        row = (
            connection.execute(
                select(Ticket.__table__).where(Ticket.id == target.ticket_id)
            )
            .mappings()
            .one()
        )
        pending_tickets.append(TicketRead.model_validate(row))
        target.system_message = "x" * 201  # PostgreSQL column is VARCHAR(200).

    event.listen(TicketEvent, "before_insert", corrupt_event)
    try:
        yield pending_tickets
    finally:
        event.remove(TicketEvent, "before_insert", corrupt_event)


def test_creation_event_failure_rolls_back_ticket(
    client: TestClient, db_engine: Engine
) -> None:
    payload = {
        "title": "Atomic creation",
        "description": "No ticket should survive without its creation event.",
        "environment": "staging",
        "actor": "requester",
        "comment": "Create atomically.",
    }

    # TestClient propagates the server exception; no custom API error
    # response is introduced by this test.
    with fail_event_insert() as pending, pytest.raises(DataError) as error:
        client.post("/tickets", json=payload)

    assert getattr(error.value.orig, "sqlstate", None) == "22001"
    assert len(pending) == 1
    attempted = pending[0]
    assert attempted.title == payload["title"]
    assert attempted.status == TicketStatus.OPEN
    assert attempted.outcome is None

    with create_session_factory(db_engine)() as session:
        assert session.get(Ticket, attempted.id) is None
        assert (
            session.scalars(
                select(TicketEvent).where(TicketEvent.ticket_id == attempted.id)
            ).all()
            == []
        )

    # Removing the fault restores normal writes through the same application.
    response = client.post("/tickets", json=payload)
    assert response.status_code == 201
    recovered = TicketDetail.model_validate(response.json())
    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, recovered.id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == recovered
        assert len(stored.events) == 1


@pytest.mark.parametrize(
    ("action", "expected_status", "outcome"),
    [
        ("approve", TicketStatus.APPROVED, None),
        ("reject", TicketStatus.REJECTED, None),
        ("cancel", TicketStatus.CANCELLED, None),
        ("close", TicketStatus.CLOSED, TicketOutcome.SUCCESS),
        ("close", TicketStatus.CLOSED, TicketOutcome.FAILURE),
    ],
)
def test_action_event_failure_rolls_back_ticket(
    client: TestClient,
    db_engine: Engine,
    action: str,
    expected_status: TicketStatus,
    outcome: TicketOutcome | None,
) -> None:
    created = client.post(
        "/tickets",
        json={"title": "Atomic transition", "environment": "staging", "actor": "owner"},
    )
    assert created.status_code == 201
    ticket_id = created.json()["id"]
    if action == "close":
        approved = client.post(
            f"/tickets/{ticket_id}/approve", json={"actor": "reviewer"}
        )
        assert approved.status_code == 200

    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, ticket_id)
        assert stored is not None
        before = TicketDetail.model_validate(stored)

    payload = {"actor": "worker", "comment": "Record this action atomically."}
    if outcome is not None:
        payload["outcome"] = outcome

    with fail_event_insert() as pending, pytest.raises(DataError) as error:
        client.post(f"/tickets/{ticket_id}/{action}", json=payload)

    assert getattr(error.value.orig, "sqlstate", None) == "22001"
    assert len(pending) == 1
    assert pending[0].id == ticket_id
    assert pending[0].status == expected_status
    assert pending[0].outcome == outcome

    # A fresh session must see the complete pre-request snapshot, including
    # updated_at, outcome, immutable fields, and every prior history entry.
    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, ticket_id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == before

    response = client.post(f"/tickets/{ticket_id}/{action}", json=payload)
    assert response.status_code == 200
    recovered = TicketDetail.model_validate(response.json())
    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, ticket_id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == recovered
        assert stored.status == expected_status
        assert stored.outcome == outcome
        assert recovered.events[:-1] == before.events
        assert len(recovered.events) == len(before.events) + 1
        assert recovered.events[-1].actor == payload["actor"]
        assert recovered.events[-1].outcome == outcome
