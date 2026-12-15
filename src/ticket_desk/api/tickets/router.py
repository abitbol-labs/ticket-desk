from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, select, update

from ticket_desk.api.tickets.models import (
    Ticket,
    TicketEvent,
    TicketEventType,
)
from ticket_desk.api.tickets.schemas import (
    TicketApprove,
    TicketCancel,
    TicketClose,
    TicketCreate,
    TicketDetail,
    TicketList,
    TicketReject,
)
from ticket_desk.types import TicketEnvironment, TicketStatus

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.post("", response_model=TicketDetail, status_code=201)
def create_ticket(payload: TicketCreate, request: Request) -> TicketDetail:
    with request.app.state.session_factory() as session:
        ticket = Ticket(
            title=payload.title,
            description=payload.description,
            environment=payload.environment,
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


@router.get("/{ticket_id}", response_model=TicketDetail)
def get_ticket(ticket_id: int, request: Request) -> TicketDetail:
    with request.app.state.session_factory() as session:
        ticket: Ticket | None = session.get(Ticket, ticket_id)

        if ticket is None:
            raise HTTPException(status_code=404, detail="Ticket not found")

        return TicketDetail.model_validate(ticket)


@router.get("", response_model=TicketList)
def list_tickets(
    request: Request,
    limit: Annotated[
        int, Query(ge=1, le=100, description="Maximum number of records to return.")
    ] = 20,
    offset: Annotated[
        int,
        Query(ge=0, description="Number of records to skip before returning results."),
    ] = 0,
    status: Annotated[
        TicketStatus | None,
        Query(description="Filter tickets by their current status."),
    ] = None,
    environment: Annotated[
        TicketEnvironment | None,
        Query(description="Filter tickets by environment."),
    ] = None,
) -> TicketList:
    statement = select(Ticket)
    count_statement = select(func.count()).select_from(Ticket)

    if status is not None:
        statement = statement.where(Ticket.status == status)
        count_statement = count_statement.where(Ticket.status == status)

    if environment is not None:
        statement = statement.where(Ticket.environment == environment)
        count_statement = count_statement.where(Ticket.environment == environment)

    statement = (
        statement.order_by(Ticket.created_at.desc(), Ticket.id.desc())
        .limit(limit)
        .offset(offset)
    )

    with request.app.state.session_factory() as session:
        tickets = session.scalars(statement).all()
        total = session.scalar(count_statement)

        ticket_list: TicketList = TicketList(
            items=tickets,
            total=total,
            limit=limit,
            offset=offset,
        )

        return ticket_list


@router.post("/{ticket_id}/approve", response_model=TicketDetail)
def approve_ticket(
    ticket_id: int, payload: TicketApprove, request: Request
) -> TicketDetail:
    with request.app.state.session_factory() as session:
        statement = (
            update(Ticket)
            .where(
                Ticket.id == ticket_id,
                Ticket.status == TicketStatus.OPEN,
            )
            .values(status=TicketStatus.APPROVED)
            .returning(Ticket)
        )

        ticket = session.scalars(statement).one_or_none()

        if ticket is None:
            existing_ticket = session.get(Ticket, ticket_id)

            if existing_ticket is None:
                raise HTTPException(status_code=404, detail="Ticket not found")

            raise HTTPException(
                status_code=409,
                detail=(
                    "Cannot approve ticket with status "
                    f"'{existing_ticket.status.value}'."
                ),
            )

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
        statement = (
            update(Ticket)
            .where(
                Ticket.id == ticket_id,
                Ticket.status == TicketStatus.APPROVED,
            )
            .values(status=TicketStatus.CLOSED, outcome=payload.outcome)
            .returning(Ticket)
        )

        ticket = session.scalars(statement).one_or_none()

        if ticket is None:
            existing_ticket = session.get(Ticket, ticket_id)

            if existing_ticket is None:
                raise HTTPException(status_code=404, detail="Ticket not found")

            raise HTTPException(
                status_code=409,
                detail=(
                    f"Cannot close ticket with status '{existing_ticket.status.value}'."
                ),
            )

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


@router.post("/{ticket_id}/reject", response_model=TicketDetail)
def reject_ticket(
    ticket_id: int, payload: TicketReject, request: Request
) -> TicketDetail:
    with request.app.state.session_factory() as session:
        statement = (
            update(Ticket)
            .where(
                Ticket.id == ticket_id,
                Ticket.status == TicketStatus.OPEN,
            )
            .values(status=TicketStatus.REJECTED)
            .returning(Ticket)
        )

        ticket = session.scalars(statement).one_or_none()

        if ticket is None:
            existing_ticket = session.get(Ticket, ticket_id)

            if existing_ticket is None:
                raise HTTPException(status_code=404, detail="Ticket not found")

            raise HTTPException(
                status_code=409,
                detail=(
                    "Cannot reject ticket with status "
                    f"'{existing_ticket.status.value}'."
                ),
            )

        ticket.events.append(
            TicketEvent(
                event_type=TicketEventType.REJECTED,
                actor=payload.actor,
                system_message="Ticket rejected.",
                comment=payload.comment,
            )
        )

        session.commit()

        return TicketDetail.model_validate(ticket)


@router.post("/{ticket_id}/cancel", response_model=TicketDetail)
def cancel_ticket(
    ticket_id: int, payload: TicketCancel, request: Request
) -> TicketDetail:
    with request.app.state.session_factory() as session:
        statement = (
            update(Ticket)
            .where(
                Ticket.id == ticket_id,
                Ticket.status == TicketStatus.OPEN,
            )
            .values(status=TicketStatus.CANCELLED)
            .returning(Ticket)
        )

        ticket = session.scalars(statement).one_or_none()

        if ticket is None:
            existing_ticket = session.get(Ticket, ticket_id)

            if existing_ticket is None:
                raise HTTPException(status_code=404, detail="Ticket not found")

            raise HTTPException(
                status_code=409,
                detail=(
                    "Cannot cancel ticket with status "
                    f"'{existing_ticket.status.value}'."
                ),
            )

        ticket.events.append(
            TicketEvent(
                event_type=TicketEventType.CANCELLED,
                actor=payload.actor,
                system_message="Ticket cancelled.",
                comment=payload.comment,
            )
        )

        session.commit()

        return TicketDetail.model_validate(ticket)
