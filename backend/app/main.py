import hashlib
import hmac
import json
import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .contracts import (
    CONTRACT_VERSION,
    ERROR_TAXONOMY,
    LabRun,
    LabRunRequest,
    LabRunSummary,
    LabSummary,
    DomainError,
    ErrorResponse,
    FaultInfo,
    PatternInfo,
    Principal,
    TaxonomyEntry,
)
from .policy import authorize, bind_scope
from .resilience import faults as fault_catalog
from .resilience.lab import run_lab
from .store import Store
from .telemetry import (
    attempts,
    audit,
    bulkhead_rejections,
    breaker_transitions,
    configure_tracing,
    fallbacks,
    outcomes,
    run_duration,
    runs,
    tracer,
)

logger = logging.getLogger("p40")
api_key = APIKeyHeader(name="X-API-Key", auto_error=False)
APP_VERSION = "1.0.0"
BACKEND_ROOT = Path(__file__).resolve().parent

# Allowlisted source for the Code Explained tab. Nothing outside this map can be read.
CODE_MODULES: dict[str, str] = {
    "contracts": "contracts.py",
    "policy": "policy.py",
    "store": "store.py",
    "lab": "resilience/lab.py",
    "stack": "resilience/stack.py",
    "agent": "resilience/agent.py",
    "analysis": "resilience/analysis.py",
    "categories": "resilience/categories.py",
    "faults": "resilience/faults/__init__.py",
    "latency": "resilience/faults/latency.py",
    "errors": "resilience/faults/errors.py",
    "timeouts": "resilience/faults/timeouts.py",
    "partial": "resilience/faults/partial.py",
    "circuit_breaker": "resilience/patterns/circuit_breaker.py",
    "retry": "resilience/patterns/retry.py",
    "bulkhead": "resilience/patterns/bulkhead.py",
    "timeout": "resilience/patterns/timeout.py",
    "fallback": "resilience/patterns/fallback.py",
    "main": "main.py",
}

PATTERN_CATALOG = [
    PatternInfo(name="timeout", module="resilience/patterns/timeout.py",
                activates_on="A hung or slow dependency that passes the attempt deadline",
                recovers_by="Freeing the caller so a retry or fallback can run"),
    PatternInfo(name="retry", module="resilience/patterns/retry.py",
                activates_on="A retryable failure: 503, 429, timeout, or a truncated reply",
                recovers_by="A later attempt that succeeds after full-jitter backoff"),
    PatternInfo(name="breaker", module="resilience/patterns/circuit_breaker.py",
                activates_on="Consecutive dependency failures reach the threshold",
                recovers_by="A half-open probe succeeds after the cool-down"),
    PatternInfo(name="bulkhead", module="resilience/patterns/bulkhead.py",
                activates_on="In-flight attempts reach the compartment limit",
                recovers_by="Slots free as slow attempts finish"),
    PatternInfo(name="fallback", module="resilience/patterns/fallback.py",
                activates_on="No usable reply after the stack gives up (not for unknown outcomes)",
                recovers_by="Normal answers resume once the dependency does"),
]

IdempotencyKey = Annotated[
    str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[\w.-]+$")
]


async def _authenticate(request: Request, key: str | None) -> Principal:
    if key:
        for configured, principal in request.app.state.settings.auth_keys.items():
            if hmac.compare_digest(key, configured):
                return principal
    raise DomainError(401, "AUTHENTICATION_REQUIRED", "Provide a valid X-API-Key")


async def authenticate(request: Request, key: Annotated[str | None, Depends(api_key)]) -> Principal:
    return await _authenticate(request, key)


Identity = Annotated[Principal, Depends(authenticate)]


def request_record(row: dict) -> dict:
    """Shape one simulated request for the contract: adds latency and the retry count."""
    retries = sum(1 for attempt in row["attempts"] if attempt["backoff_ms"] is not None)
    return {**row, "latency_ms": round(row["completed_ms"] - row["arrival_ms"], 2), "retries": retries}


def _fingerprint(body: LabRunRequest) -> str:
    canonical = json.dumps(body.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configured = settings or Settings.from_env()
        app.state.settings = configured
        app.state.store = Store(configured.database_url)
        tracing = configure_tracing()
        try:
            await app.state.store.initialize()
            yield
        finally:
            await app.state.store.close()
            if tracing:
                tracing.shutdown()

    app = FastAPI(
        title="P40 | Resilience Engineering Lab",
        version=APP_VERSION,
        description=(
            "Injects latency, error, timeout and partial-response faults in front of a deterministic "
            "fixture agent, then runs each request through circuit breaker, bounded retry with jittered "
            "backoff, bulkhead, timeout and fallback patterns. Every run is seeded and replayable and "
            "reports each attempt, breaker transition and outcome. All operations require X-API-Key. "
            "Viewers read; engineers and operators start runs. POST uses Idempotency-Key. No model, "
            "cloud or network call is made."
        ),
        lifespan=lifespan,
        responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422, 429, 500)},
        swagger_ui_parameters={"persistAuthorization": False},
        openapi_tags=[
            {"name": "Fault runs", "description": "Start seeded fault-injection runs and read their evidence."},
            {"name": "Contracts", "description": "Fault and pattern catalog, error taxonomy."},
            {"name": "Knowledge", "description": "Allowlisted learning source."},
            {"name": "Operations", "description": "Health, readiness and operator metrics."},
            {"name": "Session", "description": "Authenticated identity."},
        ],
    )

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    def error_response(request: Request, status: int, code: str, message: str):
        return JSONResponse(
            status_code=status,
            content={
                "error": {"code": code, "message": message},
                "request_id": getattr(request.state, "request_id", str(uuid4())),
            },
        )

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        logger.warning("request_rejected code=%s request_id=%s", exc.code, request.state.request_id)
        return error_response(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Never echo request input: purposes and correlation ids are user content.
        fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors())
        logger.warning("validation_rejected request_id=%s", request.state.request_id)
        return error_response(request, 422, "VALIDATION_FAILED", f"Invalid fields: {fields}")

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        logger.error("request_failed type=%s request_id=%s", type(exc).__name__, request.state.request_id)
        return error_response(request, 500, "INTERNAL_FAILURE", "See server logs using request_id")

    @app.get("/health/live", tags=["Operations"], summary="Process liveness")
    async def live() -> dict[str, str]:
        return {"status": "alive", "version": APP_VERSION, "contract": CONTRACT_VERSION}

    @app.get("/health/ready", tags=["Operations"], summary="Database readiness")
    async def ready(request: Request) -> dict[str, str]:
        try:
            await request.app.state.store.ready()
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            logger.error("readiness_failed type=%s", type(exc).__name__)
            raise DomainError(503, "DATABASE_UNAVAILABLE", "Database is not ready") from exc
        return {"status": "ready"}

    @app.get("/api/v1/session", tags=["Session"], summary="Authenticated identity")
    async def session(principal: Identity) -> Principal:
        return principal

    @app.get(
        "/api/v1/catalog",
        tags=["Contracts"],
        summary="Fault types and resilience patterns, one module each",
        description="Lists the four injectable fault types and the five resilience patterns with the module that implements each.",
    )
    async def catalog(principal: Identity) -> dict[str, list]:
        return {
            "faults": [FaultInfo(**entry) for entry in fault_catalog.catalog()],
            "patterns": PATTERN_CATALOG,
        }

    @app.get(
        "/api/v1/taxonomy",
        response_model=list[TaxonomyEntry],
        tags=["Contracts"],
        summary="Normalised error taxonomy",
    )
    async def taxonomy(principal: Identity) -> list[TaxonomyEntry]:
        return [
            TaxonomyEntry(category=category, retryable=retryable, http_status=status, meaning=meaning)
            for category, (retryable, status, meaning) in ERROR_TAXONOMY.items()
        ]

    @app.get(
        "/api/v1/code/{module}",
        tags=["Knowledge"],
        summary="Read one allowlisted backend module",
        description="Returns the source of one module from the allowlist. Keys, environment files and any path outside the allowlist are never readable.",
    )
    async def code(module: str, principal: Identity) -> dict[str, str]:
        if module not in CODE_MODULES:
            raise DomainError(404, "UNKNOWN_MODULE", "That module is not on the learning allowlist")
        path = BACKEND_ROOT / CODE_MODULES[module]
        return {"module": module, "path": f"app/{CODE_MODULES[module]}", "source": path.read_text()}

    @app.get("/metrics", tags=["Operations"], summary="Operator-only Prometheus metrics")
    async def metrics(principal: Identity) -> Response:
        authorize(principal, "metrics")
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    @app.post(
        "/api/v1/fault-runs",
        response_model=LabRun,
        status_code=201,
        tags=["Fault runs"],
        summary="Run seeded fault injection through the resilience stack",
        description=(
            "Sends the requested number of simulated requests to the fixture agent. Each request is "
            "faulted inside the fault window with the configured rate, then passes through the enabled "
            "patterns. The response reports every attempt, breaker transition, retry, fallback and "
            "outcome, plus percentile latency and the side-effect commit count. The same seed and "
            "settings always produce the same run. Returns 201 for a new run and 200 with the same "
            "record when the same Idempotency-Key and payload are replayed. Returns 409 when the key "
            "is reused with a different payload. Requires the run permission."
        ),
        responses={201: {"description": "Run completed"}},
    )
    async def create_run(
        body: LabRunRequest,
        request: Request,
        response: Response,
        principal: Identity,
        idempotency_key: IdempotencyKey,
    ) -> LabRun:
        authorize(principal, "run")
        bind_scope(principal, body)
        store: Store = request.app.state.store
        fingerprint = _fingerprint(body)
        replay = await store.find_by_key(principal.tenant_id, idempotency_key)
        if replay is not None:
            existing, stored_fingerprint = replay
            if stored_fingerprint != fingerprint:
                raise DomainError(409, "IDEMPOTENCY_CONFLICT", "Idempotency-Key was used with a different payload")
            response.status_code = 200
            return existing

        started = datetime.now(UTC)
        with tracer.start_as_current_span("lab.run") as span:
            span.set_attribute("lab.fault_kind", body.fault.kind)
            span.set_attribute("lab.requests", body.requests)
            with run_duration.time():
                result = run_lab(body)
            span.set_attribute("lab.served_rate", result["summary"]["served_rate"])
            trace_id = format(span.get_span_context().trace_id, "032x")
        summary = LabSummary(**result["summary"])
        run = LabRun(
            id=uuid4(),
            tenant_id=principal.tenant_id,
            caller_id=principal.caller_id,
            correlation_id=body.correlation_id,
            purpose=body.purpose,
            settings=body.model_dump(mode="json"),
            summary=summary,
            requests=[request_record(row) for row in result["requests"]],
            breaker_transitions=result["breaker_transitions"],
            trace_id=trace_id,
            created_at=started,
            completed_at=datetime.now(UTC),
        )
        try:
            await store.save(run, idempotency_key, fingerprint)
        except DomainError:
            # A concurrent request with the same key won the insert. Replay it if the payload matches.
            winner = await store.find_by_key(principal.tenant_id, idempotency_key)
            if winner is None or winner[1] != fingerprint:
                raise
            response.status_code = 200
            return winner[0]

        _record_metrics(run, body.fault.kind)
        audit("fault_run.create", principal, f"fault-run/{run.id}", "completed", request.state.request_id)
        return run

    @app.get(
        "/api/v1/fault-runs",
        response_model=list[LabRunSummary],
        tags=["Fault runs"],
        summary="List recent runs in this tenant",
        description="Returns the most recent runs for the caller's tenant, newest first.",
    )
    async def list_runs(request: Request, principal: Identity) -> list[LabRunSummary]:
        authorize(principal, "read")
        runs_for_tenant = await request.app.state.store.list(principal.tenant_id)
        return [
            LabRunSummary(
                id=run.id,
                fault_kind=run.settings["fault"]["kind"],
                patterns=run.settings["patterns"],
                requests=run.summary.total,
                served_rate=run.summary.served_rate,
                breaker_opens=run.summary.breaker_opens,
                unknown_outcome=run.summary.unknown_outcome,
                created_at=run.created_at,
            )
            for run in runs_for_tenant
        ]

    @app.get(
        "/api/v1/fault-runs/{run_id}",
        response_model=LabRun,
        tags=["Fault runs"],
        summary="Read one run with its attempts and breaker transitions",
        description="Returns the full record of one run. Runs from another tenant return 404.",
    )
    async def get_run(run_id: str, request: Request, principal: Identity) -> LabRun:
        authorize(principal, "read")
        return await request.app.state.store.get(run_id, principal.tenant_id)

    return app


def _record_metrics(run: LabRun, fault_kind: str) -> None:
    runs.labels(fault=fault_kind, status=run.status).inc()
    for request in run.requests:
        outcomes.labels(outcome=request.outcome).inc()
        for attempt in request.attempts:
            attempts.labels(result=attempt.result).inc()
            if attempt.result == "bulkhead_full":
                bulkhead_rejections.inc()
        if request.fallback_source:
            fallbacks.labels(source=request.fallback_source).inc()
    for transition in run.breaker_transitions:
        breaker_transitions.labels(to_state=transition.to_state).inc()


app = create_app()  # Settings are read at startup (lifespan), so import alone needs no secrets.
