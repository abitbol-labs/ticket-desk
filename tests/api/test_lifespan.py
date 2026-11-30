from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from ticket_desk.api.config import Settings
from ticket_desk.api.main import create_app


def test_create_app_defers_engine_creation_until_startup() -> None:
    settings = Settings(
        db_host="test_host",
        db_port=5433,
        db_name="test_db",
        db_user="test_user",
        db_password="test_password",
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    with (
        patch("ticket_desk.api.main.create_engine") as mock_create_engine,
        patch("ticket_desk.api.main.create_session_factory"),
    ):
        app = create_app(settings)

        mock_create_engine.assert_not_called()

        with TestClient(app):
            mock_create_engine.assert_called_once_with(settings)


def test_lifespan_stores_session_factory_and_disposes_engine_on_shutdown() -> None:
    settings = Settings(
        db_host="localhost",
        db_port=5433,
        db_user="test_user",
        db_password="test_password",
        db_name="test_db",
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    with (
        patch("ticket_desk.api.main.create_engine") as mock_create_engine,
        patch("ticket_desk.api.main.create_session_factory") as mock_create_factory,
    ):
        engine = mock_create_engine.return_value
        session_factory = mock_create_factory.return_value
        app = create_app(settings)

        with TestClient(app):
            mock_create_factory.assert_called_once_with(engine)
            assert app.state.session_factory is session_factory
            engine.dispose.assert_not_called()

        engine.dispose.assert_called_once_with()


def test_lifespan_disposes_engine_when_session_factory_creation_fails() -> None:
    settings = Settings(
        db_host="localhost",
        db_port=5433,
        db_user="test_user",
        db_password="test_password",
        db_name="test_db",
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    with (
        patch("ticket_desk.api.main.create_engine") as mock_create_engine,
        patch("ticket_desk.api.main.create_session_factory") as mock_create_factory,
    ):
        engine = mock_create_engine.return_value
        mock_create_factory.side_effect = RuntimeError("Factory creation failed")
        app = create_app(settings)

        with (
            pytest.raises(RuntimeError, match="Factory creation failed"),
            TestClient(app),
        ):
            pytest.fail("Startup should have failed")

        engine.dispose.assert_called_once_with()
