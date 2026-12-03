"""Unit tests for each resilience pattern in isolation: state transitions and edge rules."""

import random

import pytest

from app.resilience.categories import OK, UNAVAILABLE
from app.resilience.patterns.bulkhead import Bulkhead
from app.resilience.patterns.circuit_breaker import CircuitBreaker
from app.resilience.patterns.fallback import STATIC_ANSWER, Fallback
from app.resilience.patterns.retry import RetryPolicy
from app.resilience.patterns.timeout import cap


# circuit breaker -----------------------------------------------------------

def test_breaker_opens_at_the_threshold_and_not_before():
    breaker = CircuitBreaker(failure_threshold=3, open_ms=1000)
    breaker.record(UNAVAILABLE, 10)
    breaker.record(UNAVAILABLE, 20)
    assert breaker.state == "closed"
    breaker.record(UNAVAILABLE, 30)
    assert breaker.state == "open"
    assert breaker.transitions == [(30, "closed", "open")]


def test_open_breaker_refuses_until_the_cool_down_passes():
    breaker = CircuitBreaker(2, 1000)
    breaker.record(UNAVAILABLE, 0)
    breaker.record(UNAVAILABLE, 0)
    assert breaker.allow(999) is False
    assert breaker.state == "open"


def test_cool_down_admits_exactly_one_probe():
    breaker = CircuitBreaker(2, 1000)
    breaker.record(UNAVAILABLE, 0)
    breaker.record(UNAVAILABLE, 0)
    assert breaker.allow(1000) is True
    assert breaker.state == "half_open"
    assert breaker.allow(1001) is False  # second caller waits for the probe


def test_successful_probe_closes_the_breaker():
    breaker = CircuitBreaker(2, 1000)
    breaker.record(UNAVAILABLE, 0)
    breaker.record(UNAVAILABLE, 0)
    breaker.allow(1000)
    breaker.record(OK, 1080)
    assert breaker.state == "closed"
    assert breaker.consecutive_failures == 0
    assert [t[1:] for t in breaker.transitions] == [("closed", "open"), ("open", "half_open"), ("half_open", "closed")]


def test_failed_probe_reopens_for_a_full_cool_down():
    breaker = CircuitBreaker(2, 1000)
    breaker.record(UNAVAILABLE, 0)
    breaker.record(UNAVAILABLE, 0)
    breaker.allow(1000)
    breaker.record(UNAVAILABLE, 1050)
    assert breaker.state == "open"
    assert breaker.allow(2000) is False
    assert breaker.allow(2050) is True


def test_success_resets_the_failure_count_while_closed():
    breaker = CircuitBreaker(3, 1000)
    breaker.record(UNAVAILABLE, 0)
    breaker.record(UNAVAILABLE, 0)
    breaker.record(OK, 0)
    breaker.record(UNAVAILABLE, 0)
    assert breaker.state == "closed"


# retry ----------------------------------------------------------------------

def test_retry_only_for_retryable_categories_and_within_the_limit():
    policy = RetryPolicy(max_retries=2, base_ms=50, cap_ms=800)
    assert policy.should_retry(UNAVAILABLE, 1) is True
    assert policy.should_retry(UNAVAILABLE, 2) is True
    assert policy.should_retry(UNAVAILABLE, 3) is False
    assert policy.should_retry("unknown_remote_outcome", 1) is False
    assert policy.should_retry("deadline_exceeded", 1) is False


def test_backoff_stays_inside_the_exponential_ceiling():
    policy = RetryPolicy(max_retries=5, base_ms=50, cap_ms=800)
    rng = random.Random(11)
    for retry_number, ceiling in [(1, 50), (2, 100), (3, 200), (6, 800)]:
        for _ in range(100):
            assert 0 <= policy.backoff_ms(retry_number, rng) <= ceiling


def test_backoff_is_jittered_not_constant():
    policy = RetryPolicy(max_retries=3, base_ms=100, cap_ms=1000)
    rng = random.Random(2)
    values = {policy.backoff_ms(3, rng) for _ in range(20)}
    assert len(values) > 10


# bulkhead ----------------------------------------------------------------------

def test_bulkhead_admits_up_to_its_limit_then_sheds():
    bulkhead = Bulkhead(limit=2)
    assert bulkhead.admit(0)
    bulkhead.occupy(500)
    assert bulkhead.admit(0)
    bulkhead.occupy(500)
    assert bulkhead.admit(0) is False


def test_bulkhead_frees_slots_when_attempts_end():
    bulkhead = Bulkhead(limit=1)
    bulkhead.occupy(300)
    assert bulkhead.admit(299) is False
    assert bulkhead.admit(300) is True
    assert bulkhead.in_flight(300) == 0


# timeout ----------------------------------------------------------------------

def test_timeout_caps_a_slow_attempt_and_reports_it():
    assert cap(1500, 400, enabled=True) == (400, True)


def test_timeout_leaves_a_fast_attempt_alone():
    assert cap(120, 400, enabled=True) == (120, False)


def test_disabled_timeout_waits_the_full_duration():
    assert cap(1500, 400, enabled=False) == (1500, False)


# fallback ----------------------------------------------------------------------

def test_fallback_uses_static_defaults_before_any_success():
    assert Fallback().degrade() == ("static", STATIC_ANSWER)


def test_fallback_prefers_the_last_good_result_of_this_run():
    fallback = Fallback()
    fallback.remember(4, "TKT-0005")
    source, answer = fallback.degrade()
    assert source == "last_good"
    assert "TKT-0005" in answer
    assert answer.startswith("Degraded")
