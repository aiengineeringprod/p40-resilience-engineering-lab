"""Run one deterministic fault-injection scenario.

The run is pure: given the same settings it returns the same requests, attempts, breaker
transitions and summary. Virtual time advances by the attempt durations and the backoff draws, so a
run finishes in milliseconds of real time.
"""

import random
from dataclasses import asdict

from ..contracts import LabRunRequest
from .agent import FixtureTicketAgent
from .analysis import summarize
from .patterns.bulkhead import Bulkhead
from .patterns.circuit_breaker import CircuitBreaker
from .patterns.fallback import Fallback
from .patterns.retry import RetryPolicy
from .stack import AttemptBudget, ResilienceStack, StackConfig


def run_lab(settings: LabRunRequest) -> dict:
    rng = random.Random(settings.seed)
    cfg = StackConfig(
        patterns=frozenset(settings.patterns),
        deadline_ms=settings.deadline_ms,
        attempt_timeout_ms=settings.attempt_timeout_ms,
        retry=RetryPolicy(settings.max_retries, settings.retry_base_ms, settings.retry_cap_ms),
        honour_key=settings.honour_idempotency_key,
        fault=settings.fault,
    )
    agent = FixtureTicketAgent(honour_key=settings.honour_idempotency_key)
    breaker = CircuitBreaker(settings.breaker_failure_threshold, settings.breaker_open_ms)
    bulkhead = Bulkhead(settings.bulkhead_limit)
    stack = ResilienceStack(
        cfg, rng, agent, breaker, bulkhead, Fallback(), AttemptBudget(settings.attempt_budget)
    )

    rows = []
    transitions: list[dict] = []
    for index in range(settings.requests):
        arrival = index * settings.arrival_interval_ms
        seen = len(breaker.transitions)
        rows.append(stack.execute(index, arrival))
        for at_ms, from_state, to_state in breaker.transitions[seen:]:
            transitions.append(
                {"at_ms": round(at_ms, 2), "from_state": from_state, "to_state": to_state, "request_index": index}
            )

    summary = summarize(rows, transitions, agent, stack.faults_injected)
    return {
        "requests": [asdict(row) for row in rows],
        "breaker_transitions": transitions,
        "summary": summary,
    }
