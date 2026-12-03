"""Attempt result categories and the retry rule that applies to each.

A category describes what one attempt produced. Only categories listed in RETRYABLE may be retried,
and an attempt whose side effect may already have committed is never retried unless the dependency
honours the idempotency key (see stack.py).
"""

OK = "ok"
DEPENDENCY_TIMEOUT = "dependency_timeout"
UNAVAILABLE = "unavailable"
RATE_LIMIT = "rate_limit"
PARTIAL_RESPONSE = "partial_response"
CIRCUIT_OPEN = "circuit_open"
BULKHEAD_FULL = "bulkhead_full"
UNKNOWN_REMOTE_OUTCOME = "unknown_remote_outcome"
DEADLINE_EXCEEDED = "deadline_exceeded"
BUDGET_EXHAUSTED = "budget_exhausted"

RETRYABLE = frozenset(
    {DEPENDENCY_TIMEOUT, UNAVAILABLE, RATE_LIMIT, PARTIAL_RESPONSE, CIRCUIT_OPEN, BULKHEAD_FULL}
)
# Attempts that never reached the dependency. They do not count toward the breaker.
NOT_DISPATCHED = frozenset({CIRCUIT_OPEN, BULKHEAD_FULL})


def is_retryable(category: str) -> bool:
    return category in RETRYABLE
