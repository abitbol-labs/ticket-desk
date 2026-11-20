from fastapi import APIRouter, HTTPException, Request

from ticket_desk.tickets.models import (
    Ticket,
    TicketEvent,
    TicketEventType,
    TicketStatus,
)
from ticket_desk.tickets.schemas import (
    TicketApprove,
    TicketClose,
    TicketCreate,
    TicketDetail,
)

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.get("/{ticket_id}", response_model=TicketDetail)
def get_ticket(ticket_id: int, request: Request) -> TicketDetail:
    with request.app.state.session_factory() as session:
        ticket: Ticket | None = session.get(Ticket, ticket_id)

        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket not found")

        return TicketDetail.model_validate(ticket)


@router.post("/{ticket_id}/approve", response_model=TicketDetail)
def approve_ticket(
    ticket_id: int, payload: TicketApprove, request: Request
) -> TicketDetail:
    with request.app.state.session_factory() as session:
        ticket: Ticket | None = session.get(Ticket, ticket_id)

        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket not found")

        if ticket.status != TicketStatus.OPEN:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot approve ticket with status '{ticket.status.value}'.",
            )

        ticket.status = TicketStatus.APPROVED
        ticket.events.append(
            TicketEvent(
                event_type=TicketEventType.APPROVED,
                actor=payload.actor,
                system_message="Ticket approved.",
                comment=payload.comment,
            )
        )

        session.commit()

        return TicketDetail.model_validate(ticket)


@router.post("/{ticket_id}/close", response_model=TicketDetail)
def close_ticket(
    ticket_id: int, payload: TicketClose, request: Request
) -> TicketDetail:
    with request.app.state.session_factory() as session:
        ticket: Ticket | None = session.get(Ticket, ticket_id)

        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket not found")

        if ticket.status != TicketStatus.APPROVED:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot close ticket with status '{ticket.status.value}'.",
            )

        ticket.status = TicketStatus.CLOSED
        ticket.outcome = payload.outcome
        ticket.events.append(
            TicketEvent(
                event_type=TicketEventType.CLOSED,
                actor=payload.actor,
                system_message="Ticket closed.",
                comment=payload.comment,
                outcome=payload.outcome,
            )
        )

        session.commit()

        return TicketDetail.model_validate(ticket)


@router.post("", response_model=TicketDetail, status_code=201)
def create_ticket(payload: TicketCreate, request: Request) -> TicketDetail:
    with request.app.state.session_factory() as session:
        ticket = Ticket(
            title=payload.title,
            description=payload.description,
        )
        ticket.events.append(
            TicketEvent(
                event_type=TicketEventType.CREATED,
                actor=payload.actor,
                system_message="Ticket created.",
                comment=payload.comment,
            )
        )

        session.add(ticket)
        session.commit()

        return TicketDetail.model_validate(ticket)
