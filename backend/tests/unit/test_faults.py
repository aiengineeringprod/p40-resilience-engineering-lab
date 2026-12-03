import random

import pytest

from app.contracts import FaultPlan
from app.resilience import faults
from app.resilience.faults import errors, latency, partial, timeouts


def plan(**changes) -> FaultPlan:
    values = {"kind": "error", "rate": 1.0, "window_start": 2, "window_end": 4}
    values.update(changes)
    return FaultPlan(**values)


def test_no_fault_when_kind_is_none():
    assert faults.inject(plan(kind="none"), 2, random.Random(1)) is None


@pytest.mark.parametrize("index", [0, 1, 4, 99])
def test_no_fault_outside_the_window(index):
    assert faults.inject(plan(), index, random.Random(1)) is None


@pytest.mark.parametrize("index", [2, 3])
def test_fault_inside_the_window_at_full_rate(index):
    effect = faults.inject(plan(), index, random.Random(1))
    assert effect is not None and effect.kind == "error"


def test_zero_rate_never_faults_inside_the_window():
    rng = random.Random(3)
    assert all(faults.inject(plan(rate=0.0), 2, rng) is None for _ in range(50))


def test_fraction_rate_faults_some_attempts():
    rng = random.Random(3)
    hits = sum(faults.inject(plan(rate=0.5), 2, rng) is not None for _ in range(400))
    assert 120 < hits < 280


def test_latency_adds_delay_and_marks_dispatch():
    effect = latency.build(plan(kind="latency", latency_ms=1000), random.Random(5))
    assert 800 <= effect.added_latency_ms <= 1200
    assert effect.dispatched is True


@pytest.mark.parametrize(("status", "expected_dispatch"), [(503, False), (429, False)])
def test_errors_reject_before_any_side_effect(status, expected_dispatch):
    effect = errors.build(plan(kind="error", error_status=status), random.Random(1))
    assert effect.status == status
    assert effect.dispatched is expected_dispatch


def test_timeout_hangs_for_the_configured_time():
    effect = timeouts.build(plan(kind="timeout", hang_ms=4000, post_commit_ratio=0.0), random.Random(1))
    assert effect.hang_ms == 4000
    assert effect.dispatched is False


def test_timeout_after_commit_is_dispatched_when_ratio_is_one():
    effect = timeouts.build(plan(kind="timeout", post_commit_ratio=1.0), random.Random(1))
    assert effect.dispatched is True


def test_partial_truncates_a_dispatched_reply():
    effect = partial.build(plan(kind="partial"), random.Random(1))
    assert 0 < effect.truncate_ratio < 1
    assert effect.dispatched is True


def test_catalog_lists_one_entry_per_fault_module():
    entries = faults.catalog()
    assert [entry["kind"] for entry in entries] == ["latency", "error", "timeout", "partial"]
    assert {entry["module"] for entry in entries} == {
        "faults/latency.py",
        "faults/errors.py",
        "faults/timeouts.py",
        "faults/partial.py",
    }
