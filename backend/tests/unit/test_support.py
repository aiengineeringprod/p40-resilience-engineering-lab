"""Support modules: percentiles, the fixture agent, the role gate and the tenant scope check."""

import pytest

from app.contracts import DomainError
from app.policy import authorize, bind_scope
from app.resilience.agent import FixtureTicketAgent
from app.resilience.analysis import percentile
from tests.helpers import make_request, principal


def test_nearest_rank_percentiles_do_not_interpolate():
    values = [float(v) for v in range(1, 11)]
    assert percentile(values, 50) == 5
    assert percentile(values, 95) == 10
    assert percentile(values, 99) == 10


def test_empty_sample_has_zero_percentile():
    assert percentile([], 95) == 0.0


def test_replayed_key_returns_the_original_ticket_without_a_new_commit():
    agent = FixtureTicketAgent(honour_key=True)
    _, first = agent.handle("req-0001")
    _, again = agent.handle("req-0001")
    assert first == again
    assert agent.commits == 1


def test_dependency_that_ignores_keys_commits_every_dispatch():
    agent = FixtureTicketAgent(honour_key=False)
    agent.handle("req-0001")
    agent.handle("req-0001")
    assert agent.commits == 2
    assert len(agent.tickets) == 1


def test_truncated_body_fails_validation():
    body, _ = FixtureTicketAgent(True).handle("req-0002")
    assert FixtureTicketAgent.validate(body) is True
    assert FixtureTicketAgent.validate(body[: len(body) // 2]) is False


@pytest.mark.parametrize("body", ["[]", '{"request": "x"}', "not json", ""])
def test_wrong_shapes_fail_validation(body):
    assert FixtureTicketAgent.validate(body) is False


@pytest.mark.parametrize(("role", "permission", "allowed"), [
    ("viewer", "read", True),
    ("viewer", "run", False),
    ("engineer", "run", True),
    ("engineer", "metrics", False),
    ("operator", "metrics", True),
])
def test_role_gate_denies_by_default(role, permission, allowed):
    if allowed:
        authorize(principal(role), permission)
    else:
        with pytest.raises(DomainError) as info:
            authorize(principal(role), permission)
        assert info.value.status == 403


def test_body_naming_another_tenant_is_refused():
    with pytest.raises(DomainError) as info:
        bind_scope(principal(tenant="tenant-a"), make_request(tenant_id="tenant-b"))
    assert info.value.code == "TENANT_MISMATCH"


def test_matching_scope_is_accepted():
    bind_scope(principal(tenant="tenant-a"), make_request(tenant_id="tenant-a"))
