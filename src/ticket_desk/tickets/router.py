from fastapi import APIRouter, Request

from ticket_desk.tickets.models import Ticket, TicketEvent, TicketEventType
from ticket_desk.tickets.schemas import TicketCreate, TicketDetail

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.post("", response_model=TicketCreate, status_code=201)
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
