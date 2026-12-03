"""Fault: timeout. The dependency hangs for longer than any reasonable deadline.

Some hangs happen before the dependency takes the request (nothing committed). Others happen after
it committed the write but before the reply came back (post_commit_ratio). The caller cannot tell
them apart, so the stack treats a lost reply to a write as an unknown outcome unless the dependency
honours the idempotency key, which makes a replay safe.
"""

import random

from ...contracts import FaultPlan
from .base import FaultEffect

NAME = "timeout"
TITLE = "Hung dependency"
SIMULATES = "A hanging dependency: no reply until well past the attempt deadline."
RESPONDS_WITH = "timeout (attempt deadline) and retry, or unknown outcome when a write may have committed"


def build(plan: FaultPlan, rng: random.Random) -> FaultEffect:
    dispatched = rng.random() < plan.post_commit_ratio
    return FaultEffect(kind=NAME, hang_ms=plan.hang_ms, dispatched=dispatched)
