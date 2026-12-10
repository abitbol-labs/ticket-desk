from typing import Any

import httpx2


class TicketDeskClient:
    def __init__(self, base_url: str, timeout: float) -> None:
        self.base_url = base_url
        self.timeout = timeout

    def get_ticket(self, ticket_id: int) -> dict[str, Any]:
        with httpx2.Client(base_url=self.base_url, timeout=self.timeout) as client:
            response = client.get(f"/tickets/{ticket_id}")
            response.raise_for_status()

        return response.json()
