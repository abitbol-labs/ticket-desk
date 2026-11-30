from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete
from sqlalchemy.orm import Session

from ticket_desk.api.tickets.models import (
    Ticket,
    TicketEnvironment,
    TicketEvent,
    TicketOutcome,
    TicketStatus,
)

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def empty_ticket_tables(db_engine: Engine) -> Iterator[None]:
    """Clear only the disposable test database, before and after listing tests."""

    def clear() -> None:
        with db_engine.begin() as connection:
            connection.execute(delete(TicketEvent))
            connection.execute(delete(Ticket))

    clear()
    try:
        yield
    finally:
        clear()


@pytest.fixture
def listed_tickets(db_engine: Engine) -> list[tuple[int, TicketStatus]]:
    # Equal timestamps exercise the ID tie-breaker. A newer low-ID row
    # ensures ordering is primarily by timestamp, not just descending ID.
    base = datetime(2026, 1, 1, tzinfo=UTC)
    rows: list[tuple[int, TicketStatus]] = []
    with Session(db_engine) as session:
        for index in range(25):
            status = list(TicketStatus)[index % 5]
            ticket = Ticket(
                title=f"Ticket {index}",
                environment=TicketEnvironment.LOCAL,
                status=status,
                outcome=TicketOutcome.SUCCESS
                if status == TicketStatus.CLOSED
                else None,
                created_at=base + timedelta(days=1) if index == 0 else base,
            )
            session.add(ticket)
            session.flush()
            rows.append((ticket.id, status))
        session.commit()
    return [rows[0], *reversed(rows[1:])]


def test_list_empty_database(client: TestClient) -> None:
    response = client.get("/tickets")
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_list_defaults_and_ordering(
    client: TestClient, listed_tickets: list[tuple[int, TicketStatus]]
) -> None:
    response = client.get("/tickets")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 25
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert [item["id"] for item in body["items"]] == [
        row[0] for row in listed_tickets[:20]
    ]


@pytest.mark.parametrize(
    "limit,offset", [(1, 0), (7, 7), (20, 20), (20, 25), (20, 100), (100, 0)]
)
def test_list_page_boundaries(
    client: TestClient,
    listed_tickets: list[tuple[int, TicketStatus]],
    limit: int,
    offset: int,
) -> None:
    response = client.get("/tickets", params={"limit": limit, "offset": offset})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 25
    assert body["limit"] == limit
    assert body["offset"] == offset
    assert [item["id"] for item in body["items"]] == [
        row[0] for row in listed_tickets[offset : offset + limit]
    ]


@pytest.mark.parametrize("status", list(TicketStatus))
def test_list_status_filter_and_total(
    client: TestClient,
    listed_tickets: list[tuple[int, TicketStatus]],
    status: TicketStatus,
) -> None:
    matching = [ticket_id for ticket_id, value in listed_tickets if value == status]
    response = client.get(
        "/tickets", params={"status": status.value, "limit": 2, "offset": 1}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == len(matching)
    assert body["limit"] == 2
    assert body["offset"] == 1
    assert [item["id"] for item in body["items"]] == matching[1:3]
    assert all(item["status"] == status.value for item in body["items"])


def test_list_no_matching_status(client: TestClient) -> None:
    created = client.post(
        "/tickets",
        json={"title": "Open ticket", "environment": "local", "actor": "tester"},
    )
    assert created.status_code == 201
    response = client.get("/tickets", params={"status": "closed"})
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_list_omits_history(client: TestClient) -> None:
    created = client.post(
        "/tickets",
        json={"title": "Has history", "environment": "local", "actor": "tester"},
    )
    assert created.status_code == 201
    detail = created.json()
    assert len(detail.pop("events")) == 1
    response = client.get("/tickets")
    assert response.status_code == 200
    assert response.json()["items"] == [detail]


@pytest.mark.parametrize(
    "field,value",
    [
        ("limit", "0"),
        ("limit", "-1"),
        ("limit", "101"),
        ("limit", "abc"),
        ("offset", "-1"),
        ("offset", "abc"),
        ("status", "unknown"),
    ],
)
def test_list_rejects_invalid_parameters(
    client: TestClient, field: str, value: str
) -> None:
    response = client.get("/tickets", params={field: value})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", field]


@pytest.mark.integration
def test_list_filter_by_environment(client: TestClient) -> None:
    # create 2 tickets, different environments.
    staging_response = client.post(
        "/tickets",
        json={"title": "Deploy service", "environment": "staging", "actor": "deployer"},
    )

    assert staging_response.status_code == 201

    production_response = client.post(
        "/tickets",
        json={
            "title": "Deploy service",
            "environment": "production",
            "actor": "deployer",
        },
    )

    assert production_response.status_code == 201

    response = client.get("/tickets?environment=production")

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert len(response.json()["items"]) == 1

    ticket = response.json()["items"][0]

    assert ticket["environment"] == "production"
    assert ticket["id"] == production_response.json()["id"]
