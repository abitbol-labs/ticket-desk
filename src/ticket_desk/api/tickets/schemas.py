from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ticket_desk.api.tickets.models import TicketEventType
from ticket_desk.types import TicketEnvironment, TicketOutcome, TicketStatus


class TicketCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    environment: TicketEnvironment
    actor: str = Field(min_length=1, max_length=100)
    comment: str | None = Field(default=None, max_length=1000)

    @field_validator("title", "actor", mode="before")
    @classmethod
    def trim_required_strings(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("comment", mode="before")
    @classmethod
    def blank_comment_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class TicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    environment: TicketEnvironment
    status: TicketStatus
    outcome: TicketOutcome | None
    created_at: datetime
    updated_at: datetime


class TicketList(BaseModel):
    items: list[TicketRead]
    total: int
    limit: int
    offset: int


class TicketEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    event_type: TicketEventType
    actor: str
    system_message: str
    comment: str | None
    outcome: TicketOutcome | None
    created_at: datetime


class TicketDetail(TicketRead):
    events: list[TicketEventRead]


class TicketApprove(BaseModel):
    actor: str = Field(min_length=1, max_length=100)
    comment: str | None = Field(default=None, max_length=1000)

    @field_validator("actor", mode="before")
    @classmethod
    def trim_required_strings(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("comment", mode="before")
    @classmethod
    def blank_comment_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class TicketClose(BaseModel):
    actor: str = Field(min_length=1, max_length=100)
    comment: str | None = Field(default=None, max_length=1000)
    outcome: TicketOutcome

    @field_validator("actor", mode="before")
    @classmethod
    def trim_required_strings(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("comment", mode="before")
    @classmethod
    def blank_comment_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class TicketReject(BaseModel):
    actor: str = Field(min_length=1, max_length=100)
    comment: str | None = Field(default=None, max_length=1000)

    @field_validator("actor", mode="before")
    @classmethod
    def trim_required_strings(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("comment", mode="before")
    @classmethod
    def blank_comment_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class TicketCancel(BaseModel):
    actor: str = Field(min_length=1, max_length=100)
    comment: str | None = Field(default=None, max_length=1000)

    @field_validator("actor", mode="before")
    @classmethod
    def trim_required_strings(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("comment", mode="before")
    @classmethod
    def blank_comment_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value
