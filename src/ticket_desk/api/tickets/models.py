from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ticket_desk.api.database import ModelBase


class TicketStatus(StrEnum):
    OPEN = "open"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    CLOSED = "closed"


class TicketOutcome(StrEnum):
    SUCCESS = "success"
    FAILURE = "failure"


class TicketEventType(StrEnum):
    CREATED = "created"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    CLOSED = "closed"


class TicketEnvironment(StrEnum):
    LOCAL = "local"
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class Ticket(ModelBase):
    __tablename__ = "tickets"

    __table_args__ = (
        CheckConstraint(
            "(status = 'closed' AND outcome IS NOT NULL) OR "
            "(status <> 'closed' AND outcome IS NULL)",
            name="ck_tickets_status_outcome",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(2000))

    environment: Mapped[TicketEnvironment] = mapped_column(
        SAEnum(
            TicketEnvironment,
            name="ticket_environment",
            values_callable=lambda enum: [member.value for member in enum],
        )
    )

    outcome: Mapped[TicketOutcome | None] = mapped_column(
        SAEnum(
            TicketOutcome,
            name="ticket_outcome",
            values_callable=lambda enum: [member.value for member in enum],
        )
    )

    status: Mapped[TicketStatus] = mapped_column(
        SAEnum(
            TicketStatus,
            name="ticket_status",
            values_callable=lambda enum: [member.value for member in enum],
        ),
        server_default=TicketStatus.OPEN.value,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    events: Mapped[list[TicketEvent]] = relationship(
        back_populates="ticket",
        order_by=lambda: (TicketEvent.created_at, TicketEvent.id),
    )


class TicketEvent(ModelBase):
    __tablename__ = "ticket_events"

    __table_args__ = (
        CheckConstraint(
            "(event_type = 'closed' AND outcome IS NOT NULL) OR "
            "(event_type <> 'closed' AND outcome IS NULL)",
            name="ck_tickets_event_type_outcome",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)

    actor: Mapped[str] = mapped_column(String(100))
    comment: Mapped[str | None] = mapped_column(String(1000))
    system_message: Mapped[str] = mapped_column(String(200))

    event_type: Mapped[TicketEventType] = mapped_column(
        SAEnum(
            TicketEventType,
            name="ticket_event_type",
            values_callable=lambda enum: [member.value for member in enum],
        )
    )

    outcome: Mapped[TicketOutcome | None] = mapped_column(
        SAEnum(
            TicketOutcome,
            name="ticket_outcome",
            values_callable=lambda enum: [member.value for member in enum],
        )
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    ticket: Mapped[Ticket] = relationship(
        back_populates="events",
    )
