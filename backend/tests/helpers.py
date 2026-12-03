import random

from app.contracts import FaultPlan, LabRunRequest, Principal
from app.resilience.agent import FixtureTicketAgent
from app.resilience.patterns.bulkhead import Bulkhead
from app.resilience.patterns.circuit_breaker import CircuitBreaker
from app.resilience.patterns.fallback import Fallback
from app.resilience.patterns.retry import RetryPolicy
from app.resilience.stack import AttemptBudget, ResilienceStack, StackConfig

ALL = ("timeout", "retry", "breaker", "bulkhead", "fallback")


def principal(role: str = "engineer", tenant: str = "tenant-a") -> Principal:
    return Principal(tenant_id=tenant, caller_id="engineer", role=role)


def make_request(**changes) -> LabRunRequest:
    values = {"tenant_id": "tenant-a", "caller_id": "engineer", "purpose": "Unit test fault run"}
    values.update(changes)
    return LabRunRequest(**values)


def make_stack(
    *,
    patterns=ALL,
    fault: dict | None = None,
    honour: bool = True,
    retries: int = 2,
    threshold: int = 3,
    open_ms: float = 1000,
    bulkhead_limit: int = 4,
    seed: int = 7,
    deadline_ms: float = 3000,
    attempt_timeout_ms: float = 400,
    budget: int = 400,
):
    """Build one stack with its own state, so unit tests can drive single requests."""
    rng = random.Random(seed)
    cfg = StackConfig(
        patterns=frozenset(patterns),
        deadline_ms=deadline_ms,
        attempt_timeout_ms=attempt_timeout_ms,
        retry=RetryPolicy(retries, 50, 800),
        honour_key=honour,
        fault=FaultPlan(**(fault or {"kind": "none"})),
    )
    agent = FixtureTicketAgent(honour_key=honour)
    breaker = CircuitBreaker(threshold, open_ms)
    bulkhead = Bulkhead(bulkhead_limit)
    stack = ResilienceStack(cfg, rng, agent, breaker, bulkhead, Fallback(), AttemptBudget(budget))
    return stack, agent, breaker
