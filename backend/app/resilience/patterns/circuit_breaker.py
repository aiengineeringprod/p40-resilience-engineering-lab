"""Pattern: circuit breaker.

closed     -> calls flow; consecutive failures are counted.
open       -> calls are refused without touching the dependency, for open_ms of virtual time.
half_open  -> after open_ms, exactly one probe call is admitted. A success closes the breaker;
              a failure opens it again for another full open_ms.

Every change of state is recorded with its virtual timestamp so the UI can animate the transitions.
"""

from dataclasses import dataclass, field

from ..categories import OK


@dataclass
class CircuitBreaker:
    failure_threshold: int
    open_ms: float
    state: str = "closed"
    consecutive_failures: int = 0
    opened_at: float | None = None
    probe_in_flight: bool = False
    transitions: list[tuple[float, str, str]] = field(default_factory=list)

    def _move(self, to_state: str, now: float) -> None:
        if to_state != self.state:
            self.transitions.append((now, self.state, to_state))
            self.state = to_state

    def allow(self, now: float) -> bool:
        """Decide whether one attempt may reach the dependency at virtual time `now`."""
        if self.state == "open":
            if self.opened_at is not None and now - self.opened_at >= self.open_ms:
                self._move("half_open", now)
            else:
                return False
        if self.state == "half_open":
            if self.probe_in_flight:
                return False
            self.probe_in_flight = True
        return True

    def record(self, category: str, now: float) -> None:
        """Feed back the outcome of an attempt that did reach the dependency."""
        if category == OK:
            self.consecutive_failures = 0
            self.probe_in_flight = False
            self._move("closed", now)
            return
        self.consecutive_failures += 1
        if self.state == "half_open":
            self.probe_in_flight = False
            self.opened_at = now
            self._move("open", now)
        elif self.state == "closed" and self.consecutive_failures >= self.failure_threshold:
            self.opened_at = now
            self._move("open", now)
