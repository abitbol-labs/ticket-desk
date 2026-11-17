import os
import subprocess
from collections.abc import Iterator

import pytest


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
