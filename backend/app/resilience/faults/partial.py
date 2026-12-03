"""Fault: partial response. The dependency committed the write, then the reply was cut short.

The body is truncated, so the response fails validation. The dependency did dispatch the request,
so this is retryable only when the dependency honours the idempotency key.
"""

import random

from ...contracts import FaultPlan
from .base import FaultEffect

NAME = "partial"
TITLE = "Truncated reply"
SIMULATES = "A connection cut mid-reply: the JSON body arrives incomplete."
RESPONDS_WITH = "validation rejects the body, then retry (with an idempotency key) or unknown outcome"
TRUNCATE_RATIO = 0.5


def build(plan: FaultPlan, rng: random.Random) -> FaultEffect:
    del plan, rng  # truncation is fixed so the fixture run is reproducible
    return FaultEffect(kind=NAME, truncate_ratio=TRUNCATE_RATIO, dispatched=True)
