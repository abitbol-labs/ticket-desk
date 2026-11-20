from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from ticket_desk.database import create_session_factory
from ticket_desk.tickets.models import (
    Ticket,
    TicketEventType,
    TicketOutcome,
    TicketStatus,
)
from ticket_desk.tickets.schemas import TicketDetail, TicketEventRead


@pytest.mark.integration
def test_ticket_creation(
    db_engine: Engine,
    client: TestClient,
) -> None:
    test_title = "Test onboarding service"
    test_description = "Test onboarding a new AWS service."
    test_actor = "test-actor"
    test_comment = "AWS Lambda Service"

    payload = {
        "title": test_title,
        "description": test_description,
        "actor": test_actor,
        "comment": test_comment,
    }

    dt_before = datetime.now(UTC)
    response = client.post("/tickets", json=payload)
    dt_after = datetime.now(UTC)

    assert response.status_code == 201

    # test api response ticket
    response_ticket: TicketDetail = TicketDetail(**response.json())
    assert response_ticket.created_at is not None
    assert response_ticket.updated_at is not None
    assert response_ticket.title == test_title
    assert response_ticket.description == test_description
    assert response_ticket.status == TicketStatus.OPEN.value
    assert response_ticket.outcome is None
    assert len(response_ticket.events) == 1

    # test api response event
    response_event: TicketEventRead = response_ticket.events[0]
    assert response_event.ticket_id == response_ticket.id
    assert response_event.created_at is not None
    assert response_event.outcome is None
    assert response_event.system_message == "Ticket created."
    assert response_event.event_type == TicketEventType.CREATED.value
    assert response_event.actor == test_actor
    assert response_event.comment == test_comment

    # validate timestamps for create and update
    # small tolerance for clock differences between python and postgresql
    tolerance = timedelta(seconds=2)
    for timestamp in (
        response_ticket.created_at,
        response_ticket.updated_at,
        response_event.created_at,
    ):
        assert timestamp.utcoffset() is not None
        assert dt_before - tolerance <= timestamp <= dt_after + tolerance

    session_factory = create_session_factory(db_engine)

    with session_factory() as session:
        stored_ticket = session.get(Ticket, response_ticket.id)

        # test persistent ticket
        assert stored_ticket is not None
        assert stored_ticket.title == test_title
        assert stored_ticket.description == test_description
        assert stored_ticket.outcome is None
        assert stored_ticket.created_at == response_ticket.created_at
        assert stored_ticket.updated_at == response_ticket.updated_at
        assert len(stored_ticket.events) == 1

        # test persistent event
        stored_event = stored_ticket.events[0]
        assert stored_event.id == response_event.id
        assert stored_event.ticket_id == stored_ticket.id
        assert stored_event.ticket is stored_ticket
        assert stored_event.outcome is None
        assert stored_event.comment == test_comment
        assert stored_event.actor == test_actor
        assert stored_event.event_type == TicketEventType.CREATED
        assert stored_event.system_message == "Ticket created."
        assert stored_event.created_at == response_event.created_at


@pytest.mark.integration
def test_get_ticket(client: TestClient) -> None:
    # create a ticket using api post
    test_title = "Test onboarding service"
    test_description = "Test onboarding a new AWS service."
    test_actor = "test-actor"
    test_comment = "AWS Lambda Service"

    payload = {
        "title": test_title,
        "description": test_description,
        "actor": test_actor,
        "comment": test_comment,
    }

    create_response = client.post("/tickets", json=payload)

    assert create_response.status_code == 201

    ticket_id = create_response.json()["id"]

    # retrieve ticket using api get
    read_response = client.get(f"/tickets/{ticket_id}")

    assert read_response.status_code == 200

    # test api response ticket
    response_ticket: TicketDetail = TicketDetail(**read_response.json())
    assert response_ticket.id == ticket_id
    assert response_ticket.created_at is not None
    assert response_ticket.updated_at is not None
    assert response_ticket.title == test_title
    assert response_ticket.description == test_description
    assert response_ticket.status == TicketStatus.OPEN.value
    assert response_ticket.outcome is None
    assert len(response_ticket.events) == 1

    # test api response event
    response_event: TicketEventRead = response_ticket.events[0]
    assert response_event.ticket_id == response_ticket.id
    assert response_event.created_at is not None
    assert response_event.outcome is None
    assert response_event.system_message == "Ticket created."
    assert response_event.event_type == TicketEventType.CREATED.value
    assert response_event.actor == test_actor
    assert response_event.comment == test_comment


@pytest.mark.integration
def test_get_ticket_returns_404_for_invalid_id(client: TestClient) -> None:
    response = client.get("/tickets/-1")

    assert response.status_code == 404
    assert response.json() == {"detail": "Ticket not found"}


@pytest.mark.integration
def test_approve_ticket(client: TestClient, db_engine: Engine) -> None:
    created = client.post(
        "/tickets",
        json={"title": "Deploy service", "description": "Staging", "actor": "deployer"},
    )
    assert created.status_code == 201
    original = TicketDetail.model_validate(created.json())

    response = client.post(
        f"/tickets/{original.id}/approve",
        json={"actor": "reviewer", "comment": "Ready to deploy."},
    )
    assert response.status_code == 200
    approved = TicketDetail.model_validate(response.json())
    assert approved.id == original.id
    assert approved.status == TicketStatus.APPROVED
    assert approved.outcome is None
    assert approved.title == original.title
    assert approved.description == original.description
    assert approved.created_at == original.created_at
    assert approved.updated_at >= original.updated_at
    assert len(approved.events) == 2
    assert approved.events[0] == original.events[0]
    event = approved.events[1]
    assert event.ticket_id == original.id
    assert event.event_type == TicketEventType.APPROVED
    assert event.actor == "reviewer"
    assert event.comment == "Ready to deploy."
    assert event.system_message == "Ticket approved."
    assert event.outcome is None
    assert event.created_at.utcoffset() is not None

    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, original.id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == approved


@pytest.mark.integration
def test_approve_missing_ticket_returns_404(client: TestClient) -> None:
    response = client.post("/tickets/-1/approve", json={"actor": "reviewer"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Ticket not found"}


@pytest.mark.integration
def test_approve_already_approved_ticket_returns_409(
    client: TestClient, db_engine: Engine
) -> None:
    created = client.post(
        "/tickets", json={"title": "Deploy service", "actor": "deployer"}
    )
    assert created.status_code == 201
    ticket_id = created.json()["id"]
    first = client.post(f"/tickets/{ticket_id}/approve", json={"actor": "reviewer"})
    assert first.status_code == 200
    assert first.json()["events"][-1]["comment"] is None

    repeated = client.post(
        f"/tickets/{ticket_id}/approve",
        json={"actor": "another-reviewer", "comment": "Repeated request"},
    )
    assert repeated.status_code == 409
    assert repeated.json() == {
        "detail": "Cannot approve ticket with status 'approved'."
    }
    fetched = client.get(f"/tickets/{ticket_id}")
    assert fetched.status_code == 200
    assert fetched.json() == first.json()
    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, ticket_id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == TicketDetail.model_validate(
            first.json()
        )


@pytest.mark.integration
@pytest.mark.parametrize(
    ("status", "outcome"),
    [
        (TicketStatus.REJECTED, None),
        (TicketStatus.CANCELLED, None),
        (TicketStatus.CLOSED, TicketOutcome.SUCCESS),
        (TicketStatus.CLOSED, TicketOutcome.FAILURE),
    ],
)
def test_approve_non_open_ticket_returns_409(
    client: TestClient,
    db_engine: Engine,
    status: TicketStatus,
    outcome: TicketOutcome | None,
) -> None:
    created = client.post(
        "/tickets", json={"title": "Deploy service", "actor": "deployer"}
    )
    assert created.status_code == 201
    ticket_id = created.json()["id"]
    # Set up states whose action endpoints are not implemented yet.
    with create_session_factory(db_engine)() as session:
        ticket = session.get(Ticket, ticket_id)
        assert ticket is not None
        ticket.status = status
        ticket.outcome = outcome
        session.commit()
        before = TicketDetail.model_validate(ticket)

    response = client.post(f"/tickets/{ticket_id}/approve", json={"actor": "reviewer"})
    assert response.status_code == 409
    assert response.json() == {
        "detail": f"Cannot approve ticket with status '{status.value}'."
    }
    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, ticket_id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == before
