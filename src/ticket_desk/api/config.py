from importlib.metadata import version
from typing import Literal

from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App settings
    app_title: str = "Ticket Desk API"
    app_version: str = version("ticket-desk")
    app_environment: Literal["local", "development", "staging", "production"] = "local"
    app_runtime: Literal["local", "docker", "kubernetes"] = "local"

    # Database settings
    db_host: str
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_user: str
    db_password: str
    db_name: str

    @field_validator("db_host", "db_user", "db_name")
    @classmethod
    def validate_nonblanks(cls, value: str, info: ValidationInfo) -> str:
        value = value.strip()
        if not value:
            raise ValueError(f"{info.field_name} must not be blank.")
        return value
