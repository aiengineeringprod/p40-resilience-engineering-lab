"""Fault injection in front of the fixture agent. One module per fault type.

inject() decides, for one attempt, whether the fault window and rate apply; if so it asks the
matching module to build the effect. Outside the window, or when the draw misses the rate, the
attempt reaches the fixture agent untouched.
"""

import random

from ...contracts import FaultPlan
from . import errors, latency, partial, timeouts
from .base import FaultEffect

FAULT_MODULES = {
    "latency": latency,
    "error": errors,
    "timeout": timeouts,
    "partial": partial,
}


def inject(plan: FaultPlan, request_index: int, rng: random.Random) -> FaultEffect | None:
    if plan.kind == "none":
        return None
    if not plan.window_start <= request_index < plan.window_end:
        return None
    if rng.random() >= plan.rate:
        return None
    return FAULT_MODULES[plan.kind].build(plan, rng)


def catalog() -> list[dict[str, str]]:
    return [
        {
            "kind": module.NAME,
            "title": module.TITLE,
            "module": f"faults/{file}.py",
            "simulates": module.SIMULATES,
            "pattern_that_responds": module.RESPONDS_WITH,
        }
        for file, module in (
            ("latency", latency),
            ("errors", errors),
            ("timeouts", timeouts),
            ("partial", partial),
        )
    ]
