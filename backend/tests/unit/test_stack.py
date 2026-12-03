"""Pattern activation under each fault, one request at a time.

Each test sets one fault, enables the pattern under test and asserts that the pattern fired, and
that the request ended in the outcome the pattern promises.
"""

from app.resilience.categories import (
    BULKHEAD_FULL,
    CIRCUIT_OPEN,
    DEPENDENCY_TIMEOUT,
    PARTIAL_RESPONSE,
    UNAVAILABLE,
    UNKNOWN_REMOTE_OUTCOME,
)
from tests.helpers import ALL, make_stack

ERROR_WINDOW = {"kind": "error", "rate": 1.0, "window_start": 0, "window_end": 1}


def results(row):
    return [attempt.result for attempt in row.attempts]


def test_clean_request_succeeds_on_the_first_attempt():
    stack, agent, _ = make_stack()
    row = stack.execute(0, 0.0)
    assert row.outcome == "succeeded"
    assert results(row) == ["ok"]
    assert row.ticket == "TKT-0001"
    assert agent.commits == 1


def test_retry_pattern_bounds_attempts_and_reports_the_final_error():
    stack, _, _ = make_stack(patterns=("retry",), fault=ERROR_WINDOW, retries=2)
    row = stack.execute(0, 0.0)
    assert results(row) == [UNAVAILABLE, UNAVAILABLE, UNAVAILABLE]
    assert row.outcome == "failed"
    assert row.final_error == UNAVAILABLE
    assert [a.backoff_ms is not None for a in row.attempts] == [True, True, False]


def test_fallback_pattern_turns_exhausted_retries_into_a_degraded_answer():
    stack, _, _ = make_stack(patterns=("retry", "fallback"), fault=ERROR_WINDOW)
    row = stack.execute(0, 0.0)
    assert row.outcome == "degraded"
    assert row.fallback_source == "static"
    assert row.ticket is None
    assert row.answer.startswith("Degraded")


def test_breaker_opens_and_fast_fails_the_next_request_without_touching_the_dependency():
    stack, agent, breaker = make_stack(patterns=("breaker",), fault={**ERROR_WINDOW, "window_end": 2}, threshold=2)
    first = stack.execute(0, 0.0)
    assert results(first) == [UNAVAILABLE]
    assert breaker.state == "closed"
    second = stack.execute(1, 0.0)
    assert results(second) == [UNAVAILABLE]
    assert breaker.state == "open"
    commits_before = agent.commits
    third = stack.execute(2, 0.0)
    assert results(third) == [CIRCUIT_OPEN]
    assert third.attempts[0].duration_ms == 0
    assert third.outcome == "failed"
    assert agent.commits == commits_before


def test_timeout_pattern_caps_a_slow_attempt():
    stack, _, _ = make_stack(
        patterns=("timeout",), fault={"kind": "latency", "rate": 1.0, "window_start": 0, "window_end": 1, "latency_ms": 1500}
    )
    row = stack.execute(0, 0.0)
    assert results(row) == [DEPENDENCY_TIMEOUT]
    assert row.attempts[0].duration_ms == 400


def test_without_the_timeout_pattern_the_slow_attempt_succeeds_late():
    stack, _, _ = make_stack(
        patterns=(), fault={"kind": "latency", "rate": 1.0, "window_start": 0, "window_end": 1, "latency_ms": 1500}
    )
    row = stack.execute(0, 0.0)
    assert results(row) == ["ok"]
    assert row.attempts[0].duration_ms > 1200  # latency is jittered between 0.8x and 1.2x


def test_post_commit_timeout_without_a_key_is_an_unknown_outcome_and_never_retried():
    stack, agent, _ = make_stack(
        fault={"kind": "timeout", "rate": 1.0, "window_start": 0, "window_end": 1, "post_commit_ratio": 1.0},
        honour=False,
    )
    row = stack.execute(0, 0.0)
    assert results(row) == [UNKNOWN_REMOTE_OUTCOME]
    assert row.outcome == "unknown_outcome"
    assert row.attempts[0].committed is True
    assert row.fallback_source is None
    assert agent.commits == 1


def test_post_commit_timeout_with_a_key_is_retried_without_a_duplicate_commit():
    stack, agent, _ = make_stack(
        patterns=("timeout", "retry"),
        fault={"kind": "timeout", "rate": 1.0, "window_start": 0, "window_end": 1, "post_commit_ratio": 1.0},
        honour=True,
    )
    row = stack.execute(0, 0.0)
    assert results(row) == [DEPENDENCY_TIMEOUT] * 3
    assert row.outcome == "failed"
    assert agent.commits == 1  # three dispatches, one committed ticket
    assert [a.committed for a in row.attempts] == [True, False, False]


def test_partial_reply_fails_validation_and_is_retried_only_with_a_key():
    stack, agent, _ = make_stack(
        patterns=("retry",), fault={"kind": "partial", "rate": 1.0, "window_start": 0, "window_end": 1}, honour=True
    )
    row = stack.execute(0, 0.0)
    assert results(row) == [PARTIAL_RESPONSE] * 3
    assert agent.commits == 1


def test_partial_reply_without_a_key_is_unknown_outcome():
    stack, _, _ = make_stack(
        patterns=ALL, fault={"kind": "partial", "rate": 1.0, "window_start": 0, "window_end": 1}, honour=False
    )
    row = stack.execute(0, 0.0)
    assert row.outcome == "unknown_outcome"


def test_bulkhead_sheds_a_request_when_the_compartment_is_full():
    stack, _, _ = make_stack(
        patterns=("bulkhead",),
        fault={"kind": "latency", "rate": 1.0, "window_start": 0, "window_end": 1, "latency_ms": 1500},
        bulkhead_limit=1,
    )
    first = stack.execute(0, 0.0)
    assert first.attempts[0].result == "ok"
    second = stack.execute(1, 0.0)
    assert second.attempts[0].result == BULKHEAD_FULL
    assert second.attempts[0].duration_ms == 0


def test_deadline_stops_retries_before_the_next_attempt_starts():
    stack, _, _ = make_stack(patterns=("retry",), fault=ERROR_WINDOW, retries=5, deadline_ms=120)
    row = stack.execute(0, 0.0)
    assert len(row.attempts) < 6
    assert row.final_error in {UNAVAILABLE, "deadline_exceeded"}
    assert row.completed_ms <= 120 + 0.01 or row.attempts[-1].duration_ms == 30


def test_attempt_budget_cancels_the_request_when_spent():
    stack, _, _ = make_stack(patterns=("retry",), fault=ERROR_WINDOW, budget=1)
    row = stack.execute(0, 0.0)
    assert row.final_error == "budget_exhausted"
    assert row.outcome == "failed"
