from fastapi import APIRouter, HTTPException, Request

from ticket_desk.tickets.models import Ticket, TicketEvent, TicketEventType
from ticket_desk.tickets.schemas import TicketCreate, TicketDetail

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.get("/{ticket_id}", response_model=TicketDetail)
def get_ticket(ticket_id: int, request: Request) -> TicketDetail:
    with request.app.state.session_factory() as session:
        ticket: Ticket | None = session.get(Ticket, ticket_id)

        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket not found")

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
