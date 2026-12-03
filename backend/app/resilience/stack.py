"""The resilience stack: one request, through the enabled patterns, against the faulted agent.

Order for each attempt: bulkhead admission, then breaker admission, then the dependency call (with
fault injection and the attempt timeout), then breaker and bulkhead bookkeeping. A failed attempt
goes to the retry rule. When the stack runs out of options it falls back, unless the outcome is
unknown.

Idempotency rule: a failed attempt that may have committed is retryable only when the dependency
honours the idempotency key. Otherwise it becomes unknown_remote_outcome, which is terminal.
"""

import random
from dataclasses import dataclass, field

from ..contracts import FaultPlan
from . import categories as C
from .agent import FixtureTicketAgent
from .faults import inject
from .patterns import timeout as timeout_pattern
from .patterns.bulkhead import Bulkhead
from .patterns.circuit_breaker import CircuitBreaker
from .patterns.fallback import Fallback
from .patterns.retry import RetryPolicy

DEPENDENCY_BASE_MS = 80.0
REJECT_MS = 30.0


@dataclass(frozen=True)
class StackConfig:
    patterns: frozenset[str]
    deadline_ms: float
    attempt_timeout_ms: float
    retry: RetryPolicy
    honour_key: bool
    fault: FaultPlan


class AttemptBudget:
    def __init__(self, limit: int):
        self.limit = limit
        self.used = 0

    def take(self) -> bool:
        if self.used >= self.limit:
            return False
        self.used += 1
        return True


@dataclass
class AttemptRow:
    number: int
    start_ms: float
    duration_ms: float
    fault: str | None
    result: str
    breaker_state: str
    in_flight: int
    backoff_ms: float | None
    committed: bool


@dataclass
class RequestRow:
    index: int
    arrival_ms: float
    completed_ms: float
    outcome: str
    final_error: str | None
    attempts: list[AttemptRow] = field(default_factory=list)
    fallback_source: str | None = None
    answer: str | None = None
    ticket: str | None = None


class ResilienceStack:
    def __init__(
        self,
        cfg: StackConfig,
        rng: random.Random,
        agent: FixtureTicketAgent,
        breaker: CircuitBreaker,
        bulkhead: Bulkhead,
        fallback: Fallback,
        budget: AttemptBudget,
    ):
        self.cfg = cfg
        self.rng = rng
        self.agent = agent
        self.breaker = breaker
        self.bulkhead = bulkhead
        self.fallback = fallback
        self.budget = budget
        self.faults_injected = 0

    def execute(self, index: int, arrival: float) -> RequestRow:
        use = self.cfg.patterns
        key = f"req-{index:04d}"
        deadline_at = arrival + self.cfg.deadline_ms
        t = arrival
        attempts: list[AttemptRow] = []
        final = C.OK
        ticket: str | None = None

        while True:
            if t >= deadline_at:
                final = C.DEADLINE_EXCEEDED
                break
            if not self.budget.take():
                final = C.BUDGET_EXHAUSTED
                break

            state = self.breaker.state if "breaker" in use else "n/a"
            in_flight = self.bulkhead.in_flight(t) if "bulkhead" in use else 0
            commits_before = self.agent.commits
            effect = None
            if "bulkhead" in use and not self.bulkhead.admit(t):
                cat, dur = C.BULKHEAD_FULL, 0.0
            elif "breaker" in use and not self.breaker.allow(t):
                cat, dur = C.CIRCUIT_OPEN, 0.0
            else:
                effect = inject(self.cfg.fault, index, self.rng)
                if effect is not None:
                    self.faults_injected += 1
                cat, dur, ticket_seen = self._dependency(effect, key)
                if "bulkhead" in use:
                    self.bulkhead.occupy(t + dur)
                if "breaker" in use:
                    self.breaker.record(cat, t + dur)
                if cat == C.OK:
                    ticket = ticket_seen

            row = AttemptRow(
                number=len(attempts) + 1,
                start_ms=round(t, 2),
                duration_ms=round(dur, 2),
                fault=effect.kind if effect else None,
                result=cat,
                breaker_state=state,
                in_flight=in_flight,
                backoff_ms=None,
                committed=self.agent.commits > commits_before,
            )
            attempts.append(row)
            t += dur

            if cat in (C.OK, C.UNKNOWN_REMOTE_OUTCOME):
                final = cat
                break
            if "retry" not in use or not self.cfg.retry.should_retry(cat, len(attempts)):
                final = cat
                break
            backoff = self.cfg.retry.backoff_ms(len(attempts), self.rng)
            if t + backoff >= deadline_at:
                final = cat
                break
            row.backoff_ms = backoff
            t += backoff

        return self._resolve(index, arrival, t, attempts, final, ticket, key)

    def _resolve(self, index, arrival, t, attempts, final, ticket, key):
        del key
        if final == C.OK:
            self.fallback.remember(index, ticket or "")
            outcome = "succeeded" if len(attempts) == 1 else "recovered"
            return RequestRow(
                index, arrival, round(t, 2), outcome, None, attempts,
                answer=f"Created ticket {ticket}.", ticket=ticket,
            )
        if final == C.UNKNOWN_REMOTE_OUTCOME:
            return RequestRow(index, arrival, round(t, 2), "unknown_outcome", final, attempts)
        if "fallback" in self.cfg.patterns:
            source, answer = self.fallback.degrade()
            return RequestRow(index, arrival, round(t, 2), "degraded", final, attempts, source, answer)
        return RequestRow(index, arrival, round(t, 2), "failed", final, attempts)

    def _dependency(self, effect, key: str) -> tuple[str, float, str | None]:
        """Run one attempt against the dependency. Returns (category, duration_ms, ticket)."""
        cfg = self.cfg
        honour = cfg.honour_key
        use_timeout = "timeout" in cfg.patterns
        ticket: str | None = None
        may_have_committed = False

        if effect is None or effect.kind == "latency":
            total = DEPENDENCY_BASE_MS + (effect.added_latency_ms if effect else 0.0)
            body, ticket = self.agent.handle(key, honour)
            duration, timed_out = timeout_pattern.cap(total, cfg.attempt_timeout_ms, use_timeout)
            if timed_out:
                cat, may_have_committed = C.DEPENDENCY_TIMEOUT, True
            else:
                cat = C.OK
                assert self.agent.validate(body)
        elif effect.kind == "error":
            cat = C.RATE_LIMIT if effect.status == 429 else C.UNAVAILABLE
            duration = REJECT_MS
        elif effect.kind == "timeout":
            if effect.dispatched:
                self.agent.handle(key, honour)
            duration, _ = timeout_pattern.cap(effect.hang_ms or 0.0, cfg.attempt_timeout_ms, use_timeout)
            cat, may_have_committed = C.DEPENDENCY_TIMEOUT, effect.dispatched
        else:  # partial response
            body, _ = self.agent.handle(key, honour)
            cut = body[: int(len(body) * (effect.truncate_ratio or 0.5))]
            duration = DEPENDENCY_BASE_MS
            cat, may_have_committed = C.PARTIAL_RESPONSE, True
            if self.agent.validate(cut):  # never true for a truncated body, but never assume
                cat = C.OK

        if cat != C.OK and may_have_committed and not honour:
            cat = C.UNKNOWN_REMOTE_OUTCOME
        return cat, duration, ticket if cat == C.OK else None
