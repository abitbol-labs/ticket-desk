import os
import subprocess

import pytest
from sqlalchemy import inspect

from ticket_desk.config import Settings
from ticket_desk.database import create_engine, create_session_factory
from ticket_desk.tickets.models import Ticket


@pytest.mark.integration
def test_ticket_persists_with_defaults(
    db_settings: dict[str, str],
    docker_compose: None,
) -> None:
    # Set environment variables for Settings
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

    # DB container started in fixture,
    # next apply alembic migrations
    subprocess.run(
        ["alembic", "upgrade", "head"],
        env=test_env,
        check=True,
        timeout=60,
    )

    # Define settings
    settings = Settings(
        db_host=db_settings["db_host"],
        db_port=int(db_settings["db_port"]),
        db_user=db_settings["db_user"],
        db_password=db_settings["db_password"],
        db_name=db_settings["db_name"],
        _env_file=None,
    )

    # Create db engine
    engine = create_engine(settings)
    
    try:
        # Validate table exists
        inspector = inspect(engine)

        assert inspector.has_table("tickets")
        assert inspector.has_table("ticket_events")

        # Create session factory
        session_factory = create_session_factory(engine)

        # Create a Ticket in db
        with session_factory() as session:
            ticket = Ticket(
                title="Test ticket title",
                description="Test ticket description",
            )
            session.add(ticket)
            session.commit()

            ticket_id = ticket.id

        # Retrieve Ticket by id
        with session_factory() as session:
            saved_ticket = session.get(Ticket, ticket_id)

            assert saved_ticket is not None
            assert saved_ticket.title == "Test ticket title"
            assert saved_ticket.description == "Test ticket description"
            assert saved_ticket.status == "open"
            assert saved_ticket.outcome is None
            assert saved_ticket.created_at is not None
            assert saved_ticket.updated_at is not None

    finally:
        engine.dispose()
