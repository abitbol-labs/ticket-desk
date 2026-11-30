import os
import subprocess
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from ticket_desk.api.config import Settings
from ticket_desk.api.database import create_engine
from ticket_desk.api.main import create_app


@pytest.fixture(scope="session")
def docker_compose() -> Iterator[None]:
    """
    Starts Docker Compose before integration tests and
    tears it down afterwards.
    Scope is 'session' so it runs once for all tests.
    """
    compose_file = os.path.join(os.path.dirname(__file__), "compose.test.yml")

    try:
        # Start container
        subprocess.run(
            [
                "docker",
                "compose",
                "-p",
                "ticket-desk-test",
                "-f",
                compose_file,
                "up",
                "-d",
                "--wait",
                "--wait-timeout",
                "60",
            ],
            check=True,
            timeout=120,
        )

        # Yield control to tests
        yield

    finally:
        # Teardown container
        subprocess.run(
            ["docker", "compose", "-p", "ticket-desk-test", "-f", compose_file, "down"],
            check=True,
            timeout=30,
        )


@pytest.fixture(scope="session")
def db_settings() -> dict[str, str]:
    return {
        "db_host": "127.0.0.1",
        "db_port": "5433",  # using port 5433 for test
        "db_user": "test_user",
        "db_password": "test_password",
        "db_name": "test_db",
    }


@pytest.fixture(scope="session")
def db_engine(
    db_settings: dict[str, str],
    docker_compose: None,
) -> Iterator[Engine]:
    # fixture spins up db container (docker_compose)
    # apply alembric migrations
    test_env = os.environ.copy()
    test_env.update(
        {
            "DB_HOST": db_settings["db_host"],
            "DB_PORT": str(db_settings["db_port"]),
            "DB_NAME": db_settings["db_name"],
            "DB_USER": db_settings["db_user"],
            "DB_PASSWORD": db_settings["db_password"],
        }
    )

    subprocess.run(
        ["alembic", "upgrade", "head"],
        env=test_env,  # use test vars
        check=True,
        timeout=60,
    )

    # create settings for test environment
    settings = Settings(
        db_host=db_settings["db_host"],
        db_port=int(db_settings["db_port"]),
        db_name=db_settings["db_name"],
        db_user=db_settings["db_user"],
        db_password=db_settings["db_password"],
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    # create db engine
    engine = create_engine(settings)

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def client(db_engine: Engine, db_settings: dict[str, str]) -> Iterator[TestClient]:
    """Provide a fresh API client backed by the migrated test database."""
    settings = Settings(
        db_host=db_settings["db_host"],
        db_port=int(db_settings["db_port"]),
        db_name=db_settings["db_name"],
        db_user=db_settings["db_user"],
        db_password=db_settings["db_password"],
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )
    with TestClient(create_app(settings)) as client:
        yield client
