from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )

    # Database settings
    db_host: str
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_user: str
    db_password: str
    db_name: str
