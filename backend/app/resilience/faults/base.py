"""The shape every fault module returns. A fault describes what the dependency did to one attempt.

dispatched: the dependency received the request and may have committed the side effect.
An explicit rejection (HTTP 503 or 429) is not dispatched in this sense: nothing was committed.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class FaultEffect:
    kind: str
    added_latency_ms: float = 0.0
    status: int | None = None
    hang_ms: float | None = None
    truncate_ratio: float | None = None
    dispatched: bool = False
