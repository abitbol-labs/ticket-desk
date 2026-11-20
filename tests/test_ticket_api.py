from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from ticket_desk.config import Settings
from ticket_desk.database import create_session_factory
from ticket_desk.main import create_app
from ticket_desk.tickets.models import Ticket, TicketEventType, TicketStatus
from ticket_desk.tickets.schemas import TicketDetail, TicketEventRead


@pytest.mark.integration
def test_ticket_creation(
    db_engine: Engine,
    db_settings: dict[str, str],
) -> None:
    settings = Settings(
        app_title="Test Ticket Desk API",
        app_version="1.1.1",
        db_host=db_settings["db_host"],
        db_port=int(db_settings["db_port"]),
        db_name=db_settings["db_name"],
        db_user=db_settings["db_user"],
        db_password=db_settings["db_password"],
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    app = create_app(settings)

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

    with TestClient(app) as client:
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
def test_get_ticket(
    db_engine: Engine,
    db_settings: dict[str, str],
) -> None:
    settings = Settings(
        app_title="Test Ticket Desk API",
        app_version="1.1.1",
        db_host=db_settings["db_host"],
        db_port=int(db_settings["db_port"]),
        db_name=db_settings["db_name"],
        db_user=db_settings["db_user"],
        db_password=db_settings["db_password"],
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    app = create_app(settings)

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

    with TestClient(app) as client:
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
def test_get_ticket_returns_404_for_invalid_id(
    db_engine: Engine,
    db_settings: dict[str, str],
) -> None:
    settings = Settings(
        app_title="Test Ticket Desk API",
        app_version="1.1.1",
        db_host=db_settings["db_host"],
        db_port=int(db_settings["db_port"]),
        db_name=db_settings["db_name"],
        db_user=db_settings["db_user"],
        db_password=db_settings["db_password"],
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    app = create_app(settings)

    with TestClient(app) as client:
        response = client.get("/tickets/-1")

    assert response.status_code == 404
    assert response.json() == {"detail": "Ticket not found"}
