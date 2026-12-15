from typing import Any

import httpx2

from ticket_desk.types import TicketEnvironment, TicketOutcome, TicketStatus


class TicketDeskClient:
    def __init__(self, base_url: str, timeout: float) -> None:
        self.base_url = base_url
        self.timeout = timeout

    def get_ticket(self, ticket_id: int) -> dict[str, Any]:
        with httpx2.Client(base_url=self.base_url, timeout=self.timeout) as client:
            response = client.get(f"/tickets/{ticket_id}")
            response.raise_for_status()

        return response.json()

    def list_tickets(
        self,
        limit: int,
        offset: int,
        status: TicketStatus | None = None,
        environment: TicketEnvironment | None = None,
    ) -> dict[str, Any]:
        with httpx2.Client(base_url=self.base_url, timeout=self.timeout) as client:
            params: dict[str, str | int] = {
                "limit": limit,
                "offset": offset,
            }

            if status is not None:
                params["status"] = status.value
            if environment is not None:
                params["environment"] = environment.value

            response = client.get("/tickets", params=params)
            response.raise_for_status()

        return response.json()

    def create_ticket(
        self,
        title: str,
        environment: TicketEnvironment,
        actor: str,
        description: str | None = None,
        comment: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "title": title,
            "environment": environment,
            "actor": actor,
        }

        if description is not None:
            payload["description"] = description

        if comment is not None:
            payload["comment"] = comment

        with httpx2.Client(base_url=self.base_url, timeout=self.timeout) as client:
            response = client.post(
                "/tickets",
                json=payload,
            )
            response.raise_for_status()

        return response.json()

    def approve_ticket(
        self,
        ticket_id: int,
        actor: str,
        comment: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"actor": actor}

        if comment is not None:
            payload["comment"] = comment

        with httpx2.Client(base_url=self.base_url, timeout=self.timeout) as client:
            response = client.post(
                f"/tickets/{ticket_id}/approve",
                json=payload,
            )
            response.raise_for_status()

        return response.json()

    def close_ticket(
        self,
        ticket_id: int,
        actor: str,
        outcome: TicketOutcome,
        comment: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "actor": actor,
            "outcome": outcome,
        }

        if comment is not None:
            payload["comment"] = comment

        with httpx2.Client(base_url=self.base_url, timeout=self.timeout) as client:
            response = client.post(
                f"/tickets/{ticket_id}/close",
                json=payload,
            )
            response.raise_for_status()

        return response.json()

    def reject_ticket(
        self,
        ticket_id: int,
        actor: str,
        comment: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "actor": actor,
        }

        if comment is not None:
            payload["comment"] = comment

        with httpx2.Client(base_url=self.base_url, timeout=self.timeout) as client:
            response = client.post(
                f"/tickets/{ticket_id}/reject",
                json=payload,
            )
            response.raise_for_status()

        return response.json()

    def cancel_ticket(
        self,
        ticket_id: int,
        actor: str,
        comment: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "actor": actor,
        }

        if comment is not None:
            payload["comment"] = comment

        with httpx2.Client(base_url=self.base_url, timeout=self.timeout) as client:
            response = client.post(
                f"/tickets/{ticket_id}/cancel",
                json=payload,
            )
            response.raise_for_status()

        return response.json()
