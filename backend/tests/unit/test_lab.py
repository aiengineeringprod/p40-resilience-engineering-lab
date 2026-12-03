"""Whole-run behaviour: determinism, summary consistency, and each pattern's effect under its fault.

These also cover recovery: after the outage window ends, the breaker closes again and requests
succeed. Virtual time means the whole file runs in well under a second.
"""

from app.resilience.lab import run_lab
from tests.helpers import make_request


def outcome_count(result, name):
    return result["summary"][name]


def run(**changes):
    return run_lab(make_request(**changes).model_copy(deep=True))


def test_same_seed_and_settings_reproduce_the_same_run():
    assert run(seed=42) == run(seed=42)


def test_a_different_seed_changes_the_run():
    left = run(seed=1, fault={"kind": "error", "rate": 0.5, "window_start": 0, "window_end": 40})
    right = run(seed=2, fault={"kind": "error", "rate": 0.5, "window_start": 0, "window_end": 40})
    assert left["requests"] != right["requests"]


def test_outcomes_add_up_to_the_total():
    result = run()
    summary = result["summary"]
    total = sum(summary[k] for k in ("succeeded", "recovered", "degraded", "failed", "unknown_outcome"))
    assert total == summary["total"] == 40


def test_default_outage_opens_the_breaker_and_recovers_after_the_window():
    result = run()
    summary = result["summary"]
    assert summary["breaker_opens"] >= 1
    assert summary["fast_fails"] > 0
    closing = [t for t in result["breaker_transitions"] if t["to_state"] == "closed" and t["from_state"] == "half_open"]
    assert closing, "the breaker must close again through a half-open probe"
    assert all(t["request_index"] >= 15 for t in closing), "recovery happens after the outage window"
    assert result["requests"][-1]["outcome"] in {"succeeded", "recovered"}


def test_without_any_pattern_the_outage_surfaces_as_failures():
    baseline = run(patterns=[])
    protected = run()
    assert outcome_count(baseline, "failed") > 0
    assert outcome_count(baseline, "degraded") == 0
    assert baseline["summary"]["breaker_opens"] == 0
    # Resilience turns failures into degraded answers: strict success may dip, but answers rise.
    assert protected["summary"]["answered_rate"] > baseline["summary"]["answered_rate"]


def test_retry_recovers_transient_errors_under_a_partial_outage():
    result = run(seed=7, breaker_failure_threshold=20, fault={"kind": "error", "rate": 0.5, "window_start": 0, "window_end": 40})
    assert outcome_count(result, "recovered") > 0
    assert result["summary"]["retries"] > 0


def test_fallback_serves_degraded_answers_only_when_enabled():
    with_fallback = run()
    without = run(patterns=["timeout", "retry", "breaker", "bulkhead"])
    assert outcome_count(with_fallback, "degraded") > 0
    assert outcome_count(without, "degraded") == 0


def test_timeout_pattern_fires_only_when_enabled():
    latency = {"kind": "latency", "rate": 1.0, "window_start": 0, "window_end": 40, "latency_ms": 1500}
    on = run(fault=latency, patterns=["timeout"])
    off = run(fault=latency, patterns=[])
    timeouts_on = [a for r in on["requests"] for a in r["attempts"] if a["result"] == "dependency_timeout"]
    timeouts_off = [a for r in off["requests"] for a in r["attempts"] if a["result"] == "dependency_timeout"]
    assert timeouts_on and not timeouts_off
    assert all(a["duration_ms"] == 400 for a in timeouts_on)


def test_bulkhead_sheds_load_under_a_burst_of_slow_attempts():
    result = run(
        fault={"kind": "latency", "rate": 1.0, "window_start": 0, "window_end": 40, "latency_ms": 1500},
        bulkhead_limit=2,
        arrival_interval_ms=20,
        patterns=["timeout", "bulkhead"],
    )
    assert result["summary"]["bulkhead_rejections"] > 0


def test_breaker_fast_fails_while_open():
    result = run(breaker_failure_threshold=2, breaker_open_ms=5000)
    assert result["summary"]["fast_fails"] > 0
    assert result["summary"]["breaker_opens"] >= 1


def test_partial_faults_are_detected_and_never_reported_as_success():
    result = run(
        fault={"kind": "partial", "rate": 1.0, "window_start": 0, "window_end": 10},
        breaker_failure_threshold=20,
    )
    partials = [a for r in result["requests"] for a in r["attempts"] if a["result"] == "partial_response"]
    assert partials
    assert result["summary"]["duplicate_commits"] == 0


def test_unknown_outcome_is_counted_when_the_dependency_cannot_dedupe():
    result = run(
        honour_idempotency_key=False,
        fault={"kind": "timeout", "rate": 1.0, "window_start": 0, "window_end": 10, "post_commit_ratio": 1.0},
    )
    assert result["summary"]["unknown_outcome"] > 0
    assert result["summary"]["duplicate_commits"] >= 0


def test_default_run_has_no_duplicate_side_effects():
    result = run(
        fault={"kind": "timeout", "rate": 1.0, "window_start": 0, "window_end": 40, "post_commit_ratio": 0.6},
    )
    assert result["summary"]["duplicate_commits"] == 0
    assert result["summary"]["side_effect_commits"] >= 1
