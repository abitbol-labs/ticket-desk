"""Test health endpoints."""

from fastapi.testclient import TestClient

from ticket_desk.api.config import Settings
from ticket_desk.api.main import create_app


def test_health_returns_ok_status() -> None:
    settings = Settings(
        app_title="Test API Service",
        app_version="1.1.1",
        app_environment="staging",
        app_runtime="docker",
        db_host="db_host",
        db_port=5432,
        db_user="db_user",
        db_password="db_password",
        db_name="db_name",
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    app = create_app(settings)

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "title": "Test API Service",
        "version": "1.1.1",
        "status": "OK",
        "environment": "staging",
        "runtime": "docker",
    }
