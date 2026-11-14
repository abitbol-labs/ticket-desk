"""Test health endpoints."""

from fastapi.testclient import TestClient

from ticket_desk.main import create_app


def test_health_returns_ok_status() -> None:
    app = create_app(
        title="Test API Service",
        version="1.0.0",
    )

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "title": "Test API Service",
        "version": "1.0.0",
        "status": "OK",
    }
