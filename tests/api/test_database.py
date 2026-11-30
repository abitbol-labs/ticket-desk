import pytest
from sqlalchemy import text

from ticket_desk.api.config import Settings
from ticket_desk.api.database import create_engine


@pytest.mark.integration
def test_create_engine_connects_to_db(
    db_settings: dict[str, str],
    docker_compose: None,
) -> None:
    settings = Settings(
        db_host=db_settings["db_host"],
        db_port=db_settings["db_port"],
        db_name=db_settings["db_name"],
        db_user=db_settings["db_user"],
        db_password=db_settings["db_password"],
        _env_file=None,  # pyright: ignore[reportCallIssue]
    )

    engine = create_engine(settings)

    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1")).scalar_one()

        assert result == 1

    finally:
        engine.dispose()
