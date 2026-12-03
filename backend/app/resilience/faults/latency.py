"""Fault: latency. The dependency answers correctly, but only after an injected delay.

The reply is still valid. Whether the caller waits for it depends on the timeout pattern: with the
timeout pattern on, a reply slower than the attempt deadline becomes a dependency_timeout after the
side effect was already dispatched.
"""

import random

from ...contracts import FaultPlan
from .base import FaultEffect

NAME = "latency"
TITLE = "Latency spike"
SIMULATES = "A slow dependency: correct replies arrive after an injected delay."
RESPONDS_WITH = "timeout (cuts the wait at the attempt deadline)"


def build(plan: FaultPlan, rng: random.Random) -> FaultEffect:
    added = round(plan.latency_ms * rng.uniform(0.8, 1.2), 1)
    return FaultEffect(kind=NAME, added_latency_ms=added, dispatched=True)
