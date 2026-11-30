from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text

from ticket_desk.api.database import create_session_factory
from ticket_desk.api.tickets.models import (
    Ticket,
    TicketEventType,
    TicketOutcome,
    TicketStatus,
)
from ticket_desk.api.tickets.schemas import TicketDetail, TicketEventRead


@pytest.mark.integration
def test_ticket_creation(
    db_engine: Engine,
    client: TestClient,
) -> None:
    test_title = "Test onboarding service"
    test_description = "Test onboarding a new AWS service."
    test_actor = "test-actor"
    test_comment = "AWS Lambda Service"
    test_environment = "local"

    payload = {
        "title": test_title,
        "description": test_description,
        "environment": test_environment,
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
    assert response_ticket.environment == test_environment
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
        assert stored_ticket.environment == test_environment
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
    test_environment = "local"
    test_actor = "test-actor"
    test_comment = "AWS Lambda Service"

    payload = {
        "title": test_title,
        "description": test_description,
        "environment": test_environment,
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
    assert response_ticket.environment == test_environment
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
        json={
            "title": "Deploy service",
            "description": "Staging",
            "environment": "local",
            "actor": "deployer",
        },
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
    assert approved.environment == original.environment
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
        "/tickets",
        json={
            "title": "Deploy service",
            "actor": "deployer",
            "environment": "development",
        },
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
        "/tickets",
        json={
            "title": "Deploy service",
            "actor": "deployer",
            "environment": "production",
        },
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


@pytest.fixture
def approved_ticket(client: TestClient) -> TicketDetail:
    created = client.post(
        "/tickets",
        json={
            "title": "Deploy service",
            "description": "Staging",
            "actor": "deployer",
            "environment": "staging",
        },
    )
    assert created.status_code == 201
    ticket_id = created.json()["id"]
    approved = client.post(f"/tickets/{ticket_id}/approve", json={"actor": "reviewer"})
    assert approved.status_code == 200
    return TicketDetail.model_validate(approved.json())


@pytest.mark.integration
@pytest.mark.parametrize("outcome", [TicketOutcome.SUCCESS, TicketOutcome.FAILURE])
def test_close_ticket(
    client: TestClient,
    db_engine: Engine,
    approved_ticket: TicketDetail,
    outcome: TicketOutcome,
) -> None:
    response = client.post(
        f"/tickets/{approved_ticket.id}/close",
        json={
            "actor": "deployer",
            "comment": "Work completed.",
            "outcome": outcome.value,
        },
    )
    assert response.status_code == 200
    closed = TicketDetail.model_validate(response.json())
    assert closed.id == approved_ticket.id
    assert closed.status == TicketStatus.CLOSED
    assert closed.outcome == outcome
    assert closed.title == approved_ticket.title
    assert closed.description == approved_ticket.description
    assert closed.environment == approved_ticket.environment
    assert closed.created_at == approved_ticket.created_at
    assert closed.updated_at >= approved_ticket.updated_at
    assert len(closed.events) == 3
    assert closed.events[:-1] == approved_ticket.events
    event = closed.events[-1]
    assert event.ticket_id == closed.id
    assert event.event_type == TicketEventType.CLOSED
    assert event.outcome == outcome
    assert event.actor == "deployer"
    assert event.comment == "Work completed."
    assert event.system_message == "Ticket closed."
    assert event.created_at.utcoffset() is not None
    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, closed.id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == closed


@pytest.mark.integration
def test_close_missing_ticket_returns_404(client: TestClient) -> None:
    response = client.post(
        "/tickets/-1/close", json={"actor": "deployer", "outcome": "success"}
    )
    assert response.status_code == 404
    assert response.json() == {"detail": "Ticket not found"}


@pytest.mark.integration
@pytest.mark.parametrize("retry_outcome", ["success", "failure"])
def test_close_already_closed_ticket_returns_409(
    client: TestClient,
    db_engine: Engine,
    approved_ticket: TicketDetail,
    retry_outcome: str,
) -> None:
    first = client.post(
        f"/tickets/{approved_ticket.id}/close",
        json={"actor": "deployer", "outcome": "success"},
    )
    assert first.status_code == 200
    assert first.json()["events"][-1]["comment"] is None
    repeated = client.post(
        f"/tickets/{approved_ticket.id}/close",
        json={"actor": "another-actor", "outcome": retry_outcome, "comment": "Retry"},
    )
    assert repeated.status_code == 409
    assert repeated.json() == {"detail": "Cannot close ticket with status 'closed'."}
    fetched = client.get(f"/tickets/{approved_ticket.id}")
    assert fetched.status_code == 200
    assert fetched.json() == first.json()
    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, approved_ticket.id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == TicketDetail.model_validate(
            first.json()
        )


@pytest.mark.integration
@pytest.mark.parametrize(
    "status", [TicketStatus.OPEN, TicketStatus.REJECTED, TicketStatus.CANCELLED]
)
def test_close_non_approved_ticket_returns_409(
    client: TestClient,
    db_engine: Engine,
    status: TicketStatus,
) -> None:
    created = client.post(
        "/tickets",
        json={
            "title": "Deploy service",
            "actor": "deployer",
            "environment": "staging",
        },
    )
    assert created.status_code == 201
    ticket_id = created.json()["id"]
    # Rejection/cancellation endpoints are not implemented yet.
    with create_session_factory(db_engine)() as session:
        ticket = session.get(Ticket, ticket_id)
        assert ticket is not None
        ticket.status = status
        session.commit()
        before = TicketDetail.model_validate(ticket)
    response = client.post(
        f"/tickets/{ticket_id}/close", json={"actor": "deployer", "outcome": "success"}
    )
    assert response.status_code == 409
    assert response.json() == {
        "detail": f"Cannot close ticket with status '{status.value}'."
    }
    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, ticket_id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == before


@pytest.mark.integration
@pytest.mark.parametrize(
    "outcome_fields", [{}, {"outcome": None}, {"outcome": "unknown"}]
)
def test_close_invalid_outcome_returns_422_without_changes(
    client: TestClient,
    db_engine: Engine,
    approved_ticket: TicketDetail,
    outcome_fields: dict[str, object],
) -> None:
    response = client.post(
        f"/tickets/{approved_ticket.id}/close",
        json={"actor": "deployer", **outcome_fields},
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "outcome"]
    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, approved_ticket.id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == approved_ticket


@pytest.mark.integration
@pytest.mark.parametrize(
    "action,status",
    [("reject", TicketStatus.REJECTED), ("cancel", TicketStatus.CANCELLED)],
)
@pytest.mark.parametrize("comment", [None, "No longer needed."])
def test_reject_or_cancel_ticket(
    client: TestClient,
    db_engine: Engine,
    action: str,
    status: TicketStatus,
    comment: str | None,
) -> None:
    created = client.post(
        "/tickets",
        json={
            "title": "Deploy service",
            "description": "Staging",
            "actor": "deployer",
            "environment": "production",
        },
    )
    assert created.status_code == 201
    original = TicketDetail.model_validate(created.json())
    payload = {"actor": "reviewer"}
    if comment is not None:
        payload["comment"] = comment
    response = client.post(f"/tickets/{original.id}/{action}", json=payload)
    assert response.status_code == 200
    result = TicketDetail.model_validate(response.json())
    assert result.id == original.id
    assert result.status == status
    assert result.outcome is None
    assert result.title == original.title
    assert result.description == original.description
    assert result.environment == original.environment
    assert result.created_at == original.created_at
    assert result.updated_at >= original.updated_at
    assert len(result.events) == 2
    assert result.events[0] == original.events[0]
    event = result.events[-1]
    assert event.ticket_id == original.id
    assert event.event_type == TicketEventType(status.value)
    assert event.actor == "reviewer"
    assert event.comment == comment
    assert event.system_message == f"Ticket {status.value}."
    assert event.outcome is None
    assert event.created_at.utcoffset() is not None
    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, original.id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == result
    # Repeating the operation must preserve timestamps and history, too.
    repeated = client.post(
        f"/tickets/{original.id}/{action}", json={"actor": "another-actor"}
    )
    assert repeated.status_code == 409
    assert repeated.json() == {
        "detail": f"Cannot {action} ticket with status '{status.value}'."
    }
    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, original.id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == result


@pytest.mark.integration
@pytest.mark.parametrize("action", ["reject", "cancel"])
def test_reject_or_cancel_missing_ticket_returns_404(
    client: TestClient, action: str
) -> None:
    response = client.post(f"/tickets/-1/{action}", json={"actor": "reviewer"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Ticket not found"}


@pytest.mark.integration
@pytest.mark.parametrize("action", ["reject", "cancel"])
@pytest.mark.parametrize(
    "status,outcome",
    [
        (TicketStatus.APPROVED, None),
        (TicketStatus.REJECTED, None),
        (TicketStatus.CANCELLED, None),
        (TicketStatus.CLOSED, TicketOutcome.SUCCESS),
        (TicketStatus.CLOSED, TicketOutcome.FAILURE),
    ],
)
def test_reject_or_cancel_non_open_ticket_returns_409(
    client: TestClient,
    db_engine: Engine,
    action: str,
    status: TicketStatus,
    outcome: TicketOutcome | None,
) -> None:
    # Seed each disallowed state independently of other action endpoints.
    with create_session_factory(db_engine)() as session:
        ticket = Ticket(
            title="Existing ticket", environment="local", status=status, outcome=outcome
        )
        session.add(ticket)
        session.commit()
        before = TicketDetail.model_validate(ticket)
    response = client.post(f"/tickets/{before.id}/{action}", json={"actor": "reviewer"})
    assert response.status_code == 409
    assert response.json() == {
        "detail": f"Cannot {action} ticket with status '{status.value}'."
    }
    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, before.id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == before


@pytest.mark.integration
@pytest.mark.parametrize("action", ["reject", "cancel"])
@pytest.mark.parametrize(
    "payload,field",
    [
        ({}, "actor"),
        ({"actor": " "}, "actor"),
        ({"actor": "x" * 101}, "actor"),
        ({"actor": "reviewer", "comment": "x" * 1001}, "comment"),
    ],
)
def test_reject_or_cancel_invalid_request_leaves_ticket_unchanged(
    client: TestClient,
    db_engine: Engine,
    action: str,
    payload: dict[str, str],
    field: str,
) -> None:
    created = client.post(
        "/tickets",
        json={"title": "Deploy service", "environment": "local", "actor": "deployer"},
    )
    assert created.status_code == 201
    before = TicketDetail.model_validate(created.json())
    response = client.post(f"/tickets/{before.id}/{action}", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]
    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, before.id)
        assert stored is not None
        assert TicketDetail.model_validate(stored) == before


@pytest.mark.integration
@pytest.mark.parametrize(
    ("first_action", "second_action", "first_outcome", "second_outcome"),
    [
        ("approve", "approve", None, None),
        ("approve", "reject", None, None),
        ("approve", "cancel", None, None),
        ("reject", "reject", None, None),
        ("reject", "cancel", None, None),
        ("cancel", "cancel", None, None),
        ("close", "close", TicketOutcome.SUCCESS, TicketOutcome.SUCCESS),
        ("close", "close", TicketOutcome.FAILURE, TicketOutcome.FAILURE),
        ("close", "close", TicketOutcome.SUCCESS, TicketOutcome.FAILURE),
    ],
)
def test_concurrent_actions_only_one_succeeds(
    client: TestClient,
    db_engine: Engine,
    first_action: str,
    second_action: str,
    first_outcome: TicketOutcome | None,
    second_outcome: TicketOutcome | None,
) -> None:
    created = client.post(
        "/tickets",
        json={"title": "Deploy service", "environment": "local", "actor": "deployer"},
    )

    assert created.status_code == 201

    ticket = TicketDetail.model_validate(created.json())
    ticket_id = ticket.id

    if first_action == "close":
        approved = client.post(
            f"/tickets/{ticket_id}/approve", json={"actor": "setup-reviewer"}
        )
        assert approved.status_code == 200
        ticket = TicketDetail.model_validate(approved.json())

    def act(action: str, actor: str, outcome: TicketOutcome | None) -> int:
        payload = {"actor": actor, "comment": f"Requested by {actor}."}
        if outcome is not None:
            payload["outcome"] = outcome
        response = client.post(
            f"/tickets/{ticket_id}/{action}",
            json=payload,
        )
        return response.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        # Hold the row until both requests are actually waiting in PostgreSQL.
        # Nest the transaction inside the executor so even a failed assertion
        # releases the lock before executor shutdown waits for the workers.
        with db_engine.begin() as blocker:
            blocker.execute(
                select(Ticket.id).where(Ticket.id == ticket_id).with_for_update()
            ).scalar_one()
            blocker_pid = blocker.scalar(text("SELECT pg_backend_pid()"))

            first = executor.submit(act, first_action, "actor-one", first_outcome)
            second = executor.submit(act, second_action, "actor-two", second_outcome)

            # A waiter can be blocked behind the other waiter rather than
            # directly behind our transaction. Follow the entire blocking chain.
            waiting_updates = text("""
                WITH RECURSIVE blocked(pid) AS (
                    SELECT CAST(:blocker_pid AS integer)
                    UNION
                    SELECT activity.pid
                    FROM pg_stat_activity AS activity
                    JOIN blocked ON blocked.pid = ANY(pg_blocking_pids(activity.pid))
                    WHERE activity.datname = current_database()
                )
                SELECT activity.pid
                FROM pg_stat_activity AS activity
                JOIN blocked USING (pid)
                WHERE activity.pid <> :blocker_pid
                  AND activity.wait_event_type = 'Lock'
                  AND activity.query LIKE 'UPDATE tickets SET%'
            """)

            # Autocommit gives each observation a fresh statistics snapshot.
            with db_engine.connect().execution_options(
                isolation_level="AUTOCOMMIT"
            ) as observer:
                deadline = monotonic() + 10
                while True:
                    waiting_pids = observer.scalars(
                        waiting_updates, {"blocker_pid": blocker_pid}
                    ).all()
                    if len(waiting_pids) == 2:
                        break
                    assert monotonic() < deadline, (
                        "Both action UPDATEs must overlap behind the row lock; "
                        f"observed waiting PIDs: {waiting_pids}; "
                        f"requests finished: {first.done()}, {second.done()}"
                    )
                    sleep(0.05)

        status = [
            first.result(timeout=10),
            second.result(timeout=10),
        ]

    assert sorted(status) == [200, 409]

    winner_action, winner_actor, winner_outcome = (
        (first_action, "actor-one", first_outcome)
        if status[0] == 200
        else (second_action, "actor-two", second_outcome)
    )
    expected_status = {
        "approve": TicketStatus.APPROVED,
        "reject": TicketStatus.REJECTED,
        "cancel": TicketStatus.CANCELLED,
        "close": TicketStatus.CLOSED,
    }[winner_action]

    with create_session_factory(db_engine)() as session:
        stored = session.get(Ticket, ticket_id)

        assert stored is not None
        assert stored.status == expected_status
        assert stored.outcome == winner_outcome
        assert stored.environment == ticket.environment
        assert len(stored.events) == len(ticket.events) + 1
        assert [TicketEventRead.model_validate(e) for e in stored.events[:-1]] == (
            ticket.events
        )

        event = stored.events[-1]
        assert event.event_type == TicketEventType(expected_status.value)
        assert event.actor == winner_actor
        assert event.comment == f"Requested by {winner_actor}."
        assert event.outcome == winner_outcome
        assert event.system_message == f"Ticket {expected_status.value}."
