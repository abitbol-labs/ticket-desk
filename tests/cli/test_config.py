import pytest

from ticket_desk.cli.config import Settings


def test_settings_uses_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLI_API_BASE_URL", raising=False)
    monkeypatch.delenv("CLI_API_TIMEOUT", raising=False)

    settings = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert str(settings.api_base_url) == "http://127.0.0.1:8000/"
    assert settings.api_timeout == 5.0
