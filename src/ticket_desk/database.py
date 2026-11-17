from sqlalchemy import (
    URL,
    Engine,
)
from sqlalchemy import (
    create_engine as sqla_create_engine,
)
from sqlalchemy.orm import DeclarativeBase

from ticket_desk.config import Settings


class ModelBase(DeclarativeBase): ...


def create_engine(settings: Settings) -> Engine:
    # Create db url
    db_url: URL = URL.create(
        drivername="postgresql+psycopg",
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        username=settings.db_user,
        password=settings.db_password,
    )

    return sqla_create_engine(db_url)
