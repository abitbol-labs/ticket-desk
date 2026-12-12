from unittest.mock import patch

import pytest
from pydantic import AnyHttpUrl

from ticket_desk.cli.config import Settings


@pytest.fixture(autouse=True)
def cli_settings():
    settings = Settings(
        api_base_url=AnyHttpUrl("http://127.0.0.1:8001"),
        api_timeout=3.0,
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    with patch("ticket_desk.cli.main.Settings", return_value=settings):
        yield settings
