import pytest
from pydantic import ValidationError

from app.contracts import ERROR_TAXONOMY, FaultPlan, LabRunRequest
from tests.helpers import make_request


def test_defaults_form_a_valid_run():
    request = make_request()
    assert request.requests == 40
    assert request.patterns == ["timeout", "retry", "breaker", "bulkhead", "fallback"]
    assert request.fault.kind == "error"


@pytest.mark.parametrize("count", [1, 200])
def test_request_count_boundaries_are_accepted(count):
    assert make_request(requests=count).requests == count


@pytest.mark.parametrize("count", [0, 201])
def test_request_count_outside_boundaries_is_rejected(count):
    with pytest.raises(ValidationError):
        make_request(requests=count)


def test_duplicate_patterns_are_rejected():
    with pytest.raises(ValidationError):
        make_request(patterns=["retry", "retry"])


def test_unknown_pattern_is_rejected():
    with pytest.raises(ValidationError):
        make_request(patterns=["retry", "sleep-forever"])


def test_unknown_fault_kind_is_rejected():
    with pytest.raises(ValidationError):
        make_request(fault={"kind": "meteor"})


def test_fault_window_must_be_ordered():
    with pytest.raises(ValidationError):
        FaultPlan(window_start=10, window_end=4)


def test_fault_rate_must_be_a_probability():
    with pytest.raises(ValidationError):
        FaultPlan(rate=1.5)


def test_retry_cap_cannot_be_below_base():
    with pytest.raises(ValidationError):
        make_request(retry_base_ms=500, retry_cap_ms=100)


def test_extra_fields_are_forbidden():
    with pytest.raises(ValidationError):
        LabRunRequest(
            tenant_id="t", caller_id="c", purpose="smoke test run", tenant_role="admin"
        )


@pytest.mark.parametrize("tenant", ["", "tenant with spaces", "x" * 81])
def test_tenant_identifier_pattern_is_enforced(tenant):
    with pytest.raises(ValidationError):
        make_request(tenant_id=tenant)


def test_purpose_has_a_minimum_length():
    with pytest.raises(ValidationError):
        make_request(purpose="hi")


def test_taxonomy_separates_retryable_from_terminal():
    assert ERROR_TAXONOMY["unavailable"][0] is True
    assert ERROR_TAXONOMY["circuit_open"][0] is True
    assert ERROR_TAXONOMY["unknown_remote_outcome"][0] is False
    assert ERROR_TAXONOMY["authorization"][0] is False
