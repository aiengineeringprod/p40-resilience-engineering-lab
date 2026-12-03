"""API contract, authorization, tenant isolation, idempotency and durability tests.

These need an isolated PostgreSQL database. Set TEST_DATABASE_URL to a database whose name starts
with p40_test. Without it these tests are skipped and reported as not run.
"""

import os
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.contracts import Principal
from app.main import create_app

KEY_ENGINEER = "test-eng-" + "a" * 40
KEY_OTHER = "test-oth-" + "b" * 40
KEY_OPERATOR = "test-op-" + "c" * 40
KEY_VIEWER = "test-view-" + "d" * 40

pytestmark = pytest.mark.db


def _database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set; database-backed API tests were not run")
    if not url.rsplit("/", 1)[-1].startswith("p40_test"):
        pytest.fail("TEST_DATABASE_URL must point at a database whose name starts with p40_test")
    return url


@pytest.fixture
async def client():
    tenant = f"test-{uuid4().hex[:12]}"
    settings = Settings(
        database_url=_database_url(),
        auth_keys={
            KEY_ENGINEER: Principal(tenant_id=tenant, caller_id="engineer", role="engineer"),
            KEY_OTHER: Principal(tenant_id=f"other-{tenant}", caller_id="other", role="engineer"),
            KEY_OPERATOR: Principal(tenant_id=tenant, caller_id="ops", role="operator"),
            KEY_VIEWER: Principal(tenant_id=tenant, caller_id="viewer", role="viewer"),
        },
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
            yield http, tenant


def body(tenant, **changes):
    values = {
        "tenant_id": tenant,
        "caller_id": "engineer",
        "purpose": "Contract validation run",
        "correlation_id": "api-test",
        "fault": {"kind": "error", "rate": 1.0, "window_start": 5, "window_end": 15},
    }
    values.update(changes)
    return values


def headers(key=KEY_ENGINEER, idem=None):
    result = {"X-API-Key": key}
    if idem:
        result["Idempotency-Key"] = idem
    return result


async def test_health_live_and_ready(client):
    http, _ = client
    assert (await http.get("/health/live")).json()["status"] == "alive"
    assert (await http.get("/health/ready")).json() == {"status": "ready"}


async def test_missing_or_wrong_key_is_refused(client):
    http, _ = client
    response = await http.get("/api/v1/session")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    response = await http.get("/api/v1/session", headers={"X-API-Key": "short"})
    assert response.status_code == 401


async def test_session_reports_the_credential_identity(client):
    http, tenant = client
    session = (await http.get("/api/v1/session", headers=headers())).json()
    assert session == {"tenant_id": tenant, "caller_id": "engineer", "role": "engineer"}


async def test_engineer_starts_a_run_and_the_run_is_readable(client):
    http, _ = client
    created = await http.post("/api/v1/fault-runs", json=body(client[1]), headers=headers(idem=str(uuid4())))
    assert created.status_code == 201
    run = created.json()
    assert run["summary"]["total"] == 40
    fetched = await http.get(f"/api/v1/fault-runs/{run['id']}", headers=headers())
    assert fetched.status_code == 200
    assert fetched.json()["id"] == run["id"]


async def test_viewer_can_read_but_not_run(client):
    http, tenant = client
    denied = await http.post("/api/v1/fault-runs", json=body(tenant), headers=headers(KEY_VIEWER, idem="v-1"))
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "ROLE_NOT_PERMITTED"
    assert (await http.get("/api/v1/fault-runs", headers=headers(KEY_VIEWER))).status_code == 200


async def test_replay_with_the_same_key_returns_the_same_record(client):
    http, tenant = client
    key = f"replay-{uuid4().hex[:8]}"
    first = await http.post("/api/v1/fault-runs", json=body(tenant), headers=headers(idem=key))
    second = await http.post("/api/v1/fault-runs", json=body(tenant), headers=headers(idem=key))
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]


async def test_reused_key_with_a_different_payload_is_a_conflict(client):
    http, tenant = client
    key = f"conflict-{uuid4().hex[:8]}"
    await http.post("/api/v1/fault-runs", json=body(tenant), headers=headers(idem=key))
    other = await http.post("/api/v1/fault-runs", json=body(tenant, requests=10), headers=headers(idem=key))
    assert other.status_code == 409
    assert other.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


async def test_body_naming_another_tenant_is_refused(client):
    http, _ = client
    response = await http.post("/api/v1/fault-runs", json=body("someone-else"), headers=headers(idem="t-1"))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "TENANT_MISMATCH"


async def test_other_tenant_cannot_read_a_run(client):
    http, tenant = client
    created = await http.post("/api/v1/fault-runs", json=body(tenant), headers=headers(idem=f"iso-{uuid4().hex[:6]}"))
    run_id = created.json()["id"]
    other = await http.get(f"/api/v1/fault-runs/{run_id}", headers=headers(KEY_OTHER))
    assert other.status_code == 404
    assert other.json()["error"]["code"] == "RUN_NOT_FOUND"


async def test_other_tenant_list_does_not_include_the_run(client):
    http, tenant = client
    created = await http.post("/api/v1/fault-runs", json=body(tenant), headers=headers(idem=f"list-{uuid4().hex[:6]}"))
    run_id = created.json()["id"]
    listing = (await http.get("/api/v1/fault-runs", headers=headers(KEY_OTHER))).json()
    assert run_id not in [item["id"] for item in listing]


async def test_invalid_body_returns_a_structured_422_without_echoing_input(client):
    http, tenant = client
    response = await http.post(
        "/api/v1/fault-runs", json=body(tenant, requests=0, purpose="PRIVATE-TEXT-XYZ"), headers=headers(idem="bad-1")
    )
    assert response.status_code == 422
    payload = response.json()
    assert payload["error"]["code"] == "VALIDATION_FAILED"
    assert "PRIVATE-TEXT-XYZ" not in response.text
    assert payload["request_id"]


async def test_catalog_and_taxonomy_are_served(client):
    http, _ = client
    catalog = (await http.get("/api/v1/catalog", headers=headers())).json()
    assert [f["kind"] for f in catalog["faults"]] == ["latency", "error", "timeout", "partial"]
    assert [p["name"] for p in catalog["patterns"]] == ["timeout", "retry", "breaker", "bulkhead", "fallback"]
    taxonomy = (await http.get("/api/v1/taxonomy", headers=headers())).json()
    assert any(entry["category"] == "unknown_remote_outcome" and entry["retryable"] is False for entry in taxonomy)


async def test_metrics_are_operator_only(client):
    http, _ = client
    assert (await http.get("/metrics", headers=headers())).status_code == 403
    assert (await http.get("/metrics", headers=headers(KEY_OPERATOR))).status_code == 200


async def test_code_endpoint_serves_only_allowlisted_modules(client):
    http, _ = client
    ok = await http.get("/api/v1/code/stack", headers=headers())
    assert ok.status_code == 200
    assert "class ResilienceStack" in ok.json()["source"]
    denied = await http.get("/api/v1/code/config", headers=headers())
    assert denied.status_code == 404


async def test_openapi_documents_every_operation(client):
    http, _ = client
    schema = (await http.get("/openapi.json")).json()
    for path in ("/api/v1/fault-runs", "/api/v1/fault-runs/{run_id}", "/api/v1/catalog", "/health/ready"):
        assert path in schema["paths"]
    for operations in schema["paths"].values():
        for operation in operations.values():
            assert operation.get("summary")


async def test_operator_metrics_expose_outcomes_and_breaker_transitions_after_a_run(client):
    http, tenant = client
    created = await http.post(
        "/api/v1/fault-runs", json=body(tenant), headers=headers(idem=f"metrics-{uuid4().hex[:6]}")
    )
    assert created.status_code == 201
    text = (await http.get("/metrics", headers=headers(KEY_OPERATOR))).text
    assert "p40_request_outcomes_total" in text
    assert "p40_attempts_total" in text
    assert "p40_breaker_transitions_total" in text
