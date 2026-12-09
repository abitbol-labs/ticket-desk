from pydantic import AnyHttpUrl, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="MCP_",
        extra="ignore",
    )

    api_base_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8000")
    api_timeout: float = Field(
        default=10.0,
        gt=0,
        allow_inf_nan=False,
    )
