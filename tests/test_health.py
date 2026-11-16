"""Test health endpoints."""
import pytest
from fastapi.testclient import TestClient

from ticket_desk.main import create_app


def test_health_returns_ok_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DB_HOST", "db-host")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_USER", "db-user")
    monkeypatch.setenv("DB_PASSWORD", "db-password")
    monkeypatch.setenv("DB_NAME", "db-name")
    
    app = create_app()

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "title": "Ticket Desk API",
        "version": "0.1.0",
        "status": "OK",
    }
