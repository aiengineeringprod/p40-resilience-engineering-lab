"""The fixture agent: a deterministic stand-in for a model-backed ticket service.

Each request asks the dependency to create one ticket. The first dispatch of a request key commits
the ticket. With the dependency honouring the idempotency key, a replay of the same key returns the
original ticket and commits nothing new. Without it, every dispatch commits again, and the summary
counts the extra commits as duplicates. No model, cloud or network call is made.
"""

import json

REQUIRED_KEYS = frozenset({"request", "ticket", "status"})


class FixtureTicketAgent:
    def __init__(self, honour_key: bool):
        self.honour_key = honour_key
        self.tickets: dict[str, str] = {}
        self.commits = 0

    def handle(self, key: str, honour_key: bool | None = None) -> tuple[str, str]:
        """Process one dispatched request. Returns (body, ticket)."""
        honour = self.honour_key if honour_key is None else honour_key
        if honour and key in self.tickets:
            ticket = self.tickets[key]
        else:
            self.commits += 1
            ticket = f"TKT-{self.commits:04d}"
            self.tickets[key] = ticket
        body = json.dumps({"request": key, "ticket": ticket, "status": "created"}, sort_keys=True)
        return body, ticket

    @staticmethod
    def validate(body: str) -> bool:
        """Schema check on a reply. A truncated body is not valid JSON, so it fails here."""
        try:
            parsed = json.loads(body)
        except ValueError:
            return False
        return isinstance(parsed, dict) and REQUIRED_KEYS.issubset(parsed)
