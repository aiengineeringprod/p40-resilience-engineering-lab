"""Adversarial inputs: traversal, spoofing, oversized requests and smuggled fields.

Pure checks run without a database. The HTTP checks use the same API fixture as the integration tests
and are skipped when no p40_test database is configured.
"""

import os
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.config import Settings
from app.contracts import Principal
from app.main import CODE_MODULES, create_app
from tests.helpers import make_request

KEY = "adv-eng-" + "e" * 40


def test_code_allowlist_has_no_path_escape_or_secrets():
    for name, relative in CODE_MODULES.items():
        assert ".." not in relative and not relative.startswith("/")
        assert "config" not in name and "env" not in name


@pytest.mark.parametrize("field", ["tenant_role", "is_admin", "bypass_gate"])
def test_smuggled_fields_are_rejected(field):
    with pytest.raises(ValidationError):
        make_request(**{field: True})


def test_fault_plan_cannot_smuggle_extra_knobs():
    with pytest.raises(ValidationError):
        make_request(fault={"kind": "error", "exec": "rm -rf /"})


def test_run_count_cannot_exceed_the_cap():
    with pytest.raises(ValidationError):
        make_request(requests=10_000)


def test_latency_cannot_be_set_to_an_absurd_value():
    with pytest.raises(ValidationError):
        make_request(fault={"kind": "latency", "latency_ms": 10**9})


def test_patterns_cannot_name_an_unlisted_strategy():
    with pytest.raises(ValidationError):
        make_request(patterns=["retry", "eval"])


async def test_http_traversal_and_spoofing_are_refused():
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set; HTTP adversarial checks were not run")
    tenant = f"adv-{uuid4().hex[:10]}"
    app = create_app(
        Settings(database_url=url, auth_keys={KEY: Principal(tenant_id=tenant, caller_id="engineer", role="engineer")})
    )
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
            headers = {"X-API-Key": KEY}
            traversal = await http.get("/api/v1/code/..%2Fconfig", headers=headers)
            assert traversal.status_code == 404
            spoof = await http.post(
                "/api/v1/fault-runs",
                json={"tenant_id": "victim", "caller_id": "engineer", "purpose": "spoofed tenant body"},
                headers={**headers, "Idempotency-Key": "adv-spoof-1"},
            )
            assert spoof.status_code in (403, 422)
            bad_key = await http.post(
                "/api/v1/fault-runs",
                json={"tenant_id": tenant, "caller_id": "engineer", "purpose": "bad idempotency key"},
                headers={**headers, "Idempotency-Key": "bad key with spaces"},
            )
            assert bad_key.status_code == 422
