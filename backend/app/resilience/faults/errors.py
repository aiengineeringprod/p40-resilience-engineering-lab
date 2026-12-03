"""Fault: errors. The dependency rejects the attempt with HTTP 503 or 429 before any side effect.

An explicit rejection is definitively not committed, so it is always safe to retry with backoff.
The status code decides the category: 503 becomes unavailable, 429 becomes rate_limit.
"""

import random

from ...contracts import FaultPlan
from .base import FaultEffect

NAME = "error"
TITLE = "Error burst"
SIMULATES = "A failing dependency: fast HTTP 503 or 429 rejections during a window."
RESPONDS_WITH = "retry (bounded, jittered) and the breaker (opens after consecutive failures)"


def build(plan: FaultPlan, rng: random.Random) -> FaultEffect:
    del rng  # the rejection is deterministic; the window and the rate decide when it happens
    return FaultEffect(kind=NAME, status=plan.error_status, dispatched=False)
