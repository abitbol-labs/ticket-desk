from pathlib import Path

import pytest
from pydantic import ValidationError

from ticket_desk.config import Settings


def test_settings_loads_from_environment_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_USER", "test_user")
    monkeypatch.setenv("DB_PASSWORD", "test_password")
    monkeypatch.setenv("DB_NAME", "test_db")

    # load vars from environment, not .env file
    settings = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert settings.db_host == "localhost"
    assert settings.db_port == 5432
    assert settings.db_user == "test_user"
    assert settings.db_password == "test_password"
    assert settings.db_name == "test_db"


def test_settings_loads_from_env_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # delete env
    monkeypatch.delenv("DB_HOST", raising=False)
    monkeypatch.delenv("DB_PORT", raising=False)
    monkeypatch.delenv("DB_USER", raising=False)
    monkeypatch.delenv("DB_PASSWORD", raising=False)
    monkeypatch.delenv("DB_NAME", raising=False)

    # create env file
    env_content = """\
    DB_HOST=env_file_host
    DB_USER=env_file_user
    DB_PASSWORD=env_file_password
    DB_PORT=5555
    DB_NAME=env_file_name
    """
    env_file = tmp_path / ".env"
    env_file.write_text(env_content, encoding="utf-8")

    # load settings from env file
    settings = Settings(_env_file=env_file)  # pyright: ignore[reportCallIssue]

    assert settings.db_host == "env_file_host"
    assert settings.db_user == "env_file_user"
    assert settings.db_password == "env_file_password"
    assert settings.db_port == 5555
    assert settings.db_name == "env_file_name"


def test_settings_environment_overrides_env_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # create env file
    env_content = """\
    DB_HOST=env_file_host
    DB_USER=env_file_user
    DB_PASSWORD=env_file_password
    DB_PORT=5555
    DB_NAME=env_file_name
    """
    env_file = tmp_path / ".env"
    env_file.write_text(env_content, encoding="utf-8")

    # set environment variables
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_USER", "test_user")
    monkeypatch.setenv("DB_PASSWORD", "test_password")
    monkeypatch.setenv("DB_NAME", "test_db")

    settings = Settings(_env_file=env_file)  # pyright: ignore[reportCallIssue]

    assert settings.db_host == "localhost"
    assert settings.db_port == 5432
    assert settings.db_user == "test_user"
    assert settings.db_password == "test_password"
    assert settings.db_name == "test_db"


@pytest.mark.parametrize(
    ("env_name", "blank_value"),
    [
        ("DB_HOST", ""),        # no space 
        ("DB_USER", " "),       # 1 blank space
        ("DB_PASSWORD", "  "),  # 2 blank spaces
        ("DB_NAME", "   "),     # 3 blank spaces
    ]
)
def test_blank_fields_raise_an_error(
    env_name: str,
    blank_value: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Start with valid configuration.
    values = {
        "DB_HOST": "localhost",
        "DB_PORT": "5432",
        "DB_USER": "test_user",
        "DB_PASSWORD": "test_password",
        "DB_NAME": "test_db",
    }

    for name, value in values.items():
        monkeypatch.setenv(name, value)

    # Set parametrize value
    monkeypatch.setenv(env_name, blank_value)

    with pytest.raises(
        ValidationError,
        match="must not be blank"
    ) as exc_info:        
        Settings(_env_file=None)  # pyright: ignore[reportCallIssue]


    assert any(
        error["loc"] == (env_name.lower(),)
        and (            
            error["type"] == "value_error"
        )
        for error in exc_info.value.errors()
    )


def test_missing_db_port_has_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_USER", "test_user")
    monkeypatch.setenv("DB_PASSWORD", "test_password")
    monkeypatch.setenv("DB_NAME", "test_db")
    # delete DB_PORT from environment
    monkeypatch.delenv("DB_PORT", raising=False)

    # load vars from environment, not .env file
    settings = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert settings.db_port == 5432


@pytest.mark.parametrize("test_port", ["1", "65535"])
def test_db_port_with_valid_values(
    monkeypatch: pytest.MonkeyPatch,
    test_port: str,
) -> None:
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_USER", "test_user")
    monkeypatch.setenv("DB_PASSWORD", "test_password")
    monkeypatch.setenv("DB_NAME", "test_db")

    # set field being tested
    monkeypatch.setenv("DB_PORT", test_port)

    settings = Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert settings.db_port == int(test_port)


@pytest.mark.parametrize("invalid_port", ["0", "-1", "65536"])
def test_db_port_with_invalid_numbers_raises_error(
    monkeypatch: pytest.MonkeyPatch,
    invalid_port: str,
) -> None:
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_USER", "test_user")
    monkeypatch.setenv("DB_PASSWORD", "test_password")
    monkeypatch.setenv("DB_NAME", "test_db")

    # patch invalid field being tested
    monkeypatch.setenv("DB_PORT", invalid_port)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert any(
        error["loc"] == ("db_port",)
        and (
            error["type"] == "greater_than_equal" or error["type"] == "less_than_equal"
        )
        for error in exc_info.value.errors()
    )


@pytest.mark.parametrize("invalid_port", ["A", "a", "invalid"])
def test_db_port_with_invalid_characters_raises_error(
    monkeypatch: pytest.MonkeyPatch,
    invalid_port: str,
) -> None:
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_USER", "test_user")
    monkeypatch.setenv("DB_PASSWORD", "test_password")
    monkeypatch.setenv("DB_NAME", "test_db")

    # patch invalid field being tested
    monkeypatch.setenv("DB_PORT", invalid_port)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert any(
        error["loc"] == ("db_port",) and error["type"] == "int_parsing"
        for error in exc_info.value.errors()
    )


@pytest.mark.parametrize(
    ("env_name", "field_name"),
    [
        ("DB_HOST", "db_host"),
        ("DB_USER", "db_user"),
        ("DB_PASSWORD", "db_password"),
        ("DB_NAME", "db_name"),
    ],
)
def test_missing_required_setting_raises_error(
    monkeypatch: pytest.MonkeyPatch,
    env_name: str,
    field_name: str,
) -> None:
    # Start with valid configuration.
    values = {
        "DB_HOST": "localhost",
        "DB_PORT": "5432",
        "DB_USER": "test_user",
        "DB_PASSWORD": "test_password",
        "DB_NAME": "test_db",
    }

    for name, value in values.items():
        monkeypatch.setenv(name, value)

    # Remove the field being tested.
    monkeypatch.delenv(env_name)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)  # pyright: ignore[reportCallIssue]

    assert any(
        error["loc"] == (field_name,) and error["type"] == "missing"
        for error in exc_info.value.errors()
    )
