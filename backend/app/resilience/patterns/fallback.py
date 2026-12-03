"""Pattern: fallback (degraded answer).

When the stack cannot get a usable reply, it may answer from the last good result of this run
instead of failing outright. A degraded answer is reported as `degraded`, never as success, and it
never creates a side effect. Unknown outcomes do not fall back: a write that may have committed must
not be answered as if nothing happened.
"""

from dataclasses import dataclass

STATIC_ANSWER = "Degraded: the dependency is unavailable. The request is answered from policy defaults."


@dataclass
class Fallback:
    last_good_index: int | None = None
    last_good_ticket: str | None = None

    def remember(self, index: int, ticket: str) -> None:
        self.last_good_index = index
        self.last_good_ticket = ticket

    def degrade(self) -> tuple[str, str]:
        """Return (source, answer) for a degraded reply."""
        if self.last_good_ticket is not None:
            return (
                "last_good",
                f"Degraded: answered from request {self.last_good_index} (ticket {self.last_good_ticket}).",
            )
        return ("static", STATIC_ANSWER)
