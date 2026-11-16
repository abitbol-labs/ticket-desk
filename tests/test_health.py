"""Test health endpoints."""

from fastapi.testclient import TestClient

from ticket_desk.main import create_app


def test_health_returns_ok_status() -> None:    
    app = create_app()

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "title": "Ticket Desk API",
        "version": "0.1.0",
        "status": "OK",
    }
