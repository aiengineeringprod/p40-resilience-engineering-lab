"""Versioned API contracts for the resilience engineering lab.

Every request carries tenant, caller and purpose. Tenant and caller must match the authenticated
credential; a body that names another tenant is refused. Errors use one taxonomy so callers can tell
validation, authentication, authorization, conflict, dependency timeout, rate limit, unknown remote
outcome and internal failure apart.
"""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CONTRACT_VERSION = "p40.v1"
ID_PATTERN = r"^[A-Za-z0-9_.-]+$"

Role = Literal["viewer", "engineer", "operator"]
FaultKind = Literal["none", "latency", "error", "timeout", "partial"]
Pattern = Literal["timeout", "retry", "breaker", "bulkhead", "fallback"]
Outcome = Literal["succeeded", "recovered", "degraded", "failed", "unknown_outcome"]
BreakerState = Literal["closed", "open", "half_open", "n/a"]

ALL_PATTERNS: tuple[str, ...] = ("timeout", "retry", "breaker", "bulkhead", "fallback")

# category -> (retryable, http status, meaning). Used by the taxonomy endpoint and the UI.
ERROR_TAXONOMY: dict[str, tuple[bool, int, str]] = {
    "validation": (False, 422, "Request or dependency response failed schema checks"),
    "authentication": (False, 401, "Credential missing or rejected"),
    "authorization": (False, 403, "Role or tenant scope does not permit this action"),
    "conflict": (False, 409, "Idempotency-Key was reused with a different payload"),
    "dependency_timeout": (True, 504, "The attempt exceeded its deadline before a usable reply"),
    "unavailable": (True, 503, "The dependency rejected the attempt before any side effect"),
    "rate_limit": (True, 429, "The dependency asked the caller to slow down"),
    "partial_response": (True, 502, "A truncated reply failed validation"),
    "circuit_open": (True, 503, "The breaker is open; the dependency was not called"),
    "bulkhead_full": (True, 503, "The concurrency compartment is full; the call was shed"),
    "unknown_remote_outcome": (False, 502, "A write may have committed and cannot be deduplicated"),
    "deadline_exceeded": (False, 504, "The request deadline passed before a usable reply"),
    "budget_exhausted": (False, 429, "The run attempt budget was spent"),
    "internal": (False, 500, "Unexpected local failure"),
}


class DomainError(Exception):
    """An expected failure with a stable code. Messages are fixed strings, never request echoes."""

    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(code)


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody
    request_id: str


class Principal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(pattern=ID_PATTERN, max_length=80)
    caller_id: str = Field(pattern=ID_PATTERN, max_length=80)
    role: Role


class TaxonomyEntry(BaseModel):
    category: str
    retryable: bool
    http_status: int
    meaning: str


class FaultPlan(BaseModel):
    """Which fault to inject in front of the fixture agent, and during which requests.

    The window is a range of request indexes. Inside it, each attempt is faulted with probability
    `rate`, drawn from the run's seeded generator, so the same plan always produces the same run.
    """

    model_config = ConfigDict(extra="forbid")

    kind: FaultKind = "error"
    rate: float = Field(default=1.0, ge=0, le=1)
    window_start: int = Field(default=5, ge=0, le=2000)
    window_end: int = Field(default=15, ge=0, le=2000)
    latency_ms: float = Field(default=1500, ge=10, le=30000)
    error_status: Literal[429, 503] = 503
    hang_ms: float = Field(default=5000, ge=100, le=60000)
    post_commit_ratio: float = Field(default=0.5, ge=0, le=1)

    @model_validator(mode="after")
    def window_is_ordered(self) -> "FaultPlan":
        if self.window_end < self.window_start:
            raise ValueError("window_end must be greater than or equal to window_start")
        return self


class LabRunRequest(BaseModel):
    """One deterministic fault-injection run of the fixture agent behind the resilience stack."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "tenant_id": "learning-lab",
                    "caller_id": "local-engineer",
                    "purpose": "Breaker and retry check under a 503 outage window",
                    "correlation_id": "outage-drill-01",
                    "seed": 7,
                    "requests": 40,
                    "arrival_interval_ms": 100,
                    "deadline_ms": 3000,
                    "attempt_timeout_ms": 400,
                    "max_retries": 2,
                    "retry_base_ms": 50,
                    "retry_cap_ms": 800,
                    "breaker_failure_threshold": 3,
                    "breaker_open_ms": 1000,
                    "bulkhead_limit": 4,
                    "attempt_budget": 400,
                    "patterns": ["timeout", "retry", "breaker", "bulkhead", "fallback"],
                    "honour_idempotency_key": True,
                    "fault": {
                        "kind": "error",
                        "rate": 1.0,
                        "window_start": 5,
                        "window_end": 15,
                        "latency_ms": 1500,
                        "error_status": 503,
                        "hang_ms": 5000,
                        "post_commit_ratio": 0.5,
                    },
                }
            ]
        },
    )

    tenant_id: str = Field(min_length=1, max_length=80, pattern=ID_PATTERN)
    caller_id: str = Field(min_length=1, max_length=80, pattern=ID_PATTERN)
    purpose: str = Field(min_length=5, max_length=200)
    correlation_id: str = Field(default="local-lab", min_length=1, max_length=64, pattern=r"^[\w.-]+$")
    seed: int = Field(default=7, ge=0, le=999_999)
    requests: int = Field(default=40, ge=1, le=200)
    arrival_interval_ms: float = Field(default=100, ge=10, le=2000)
    deadline_ms: float = Field(default=3000, ge=100, le=60000)
    attempt_timeout_ms: float = Field(default=400, ge=20, le=10000)
    max_retries: int = Field(default=2, ge=0, le=5)
    retry_base_ms: float = Field(default=50, ge=1, le=5000)
    retry_cap_ms: float = Field(default=800, ge=1, le=30000)
    breaker_failure_threshold: int = Field(default=3, ge=1, le=20)
    breaker_open_ms: float = Field(default=1000, ge=10, le=60000)
    bulkhead_limit: int = Field(default=4, ge=1, le=50)
    attempt_budget: int = Field(default=400, ge=1, le=2000)
    patterns: list[Pattern] = Field(default_factory=lambda: list(ALL_PATTERNS), max_length=5)
    honour_idempotency_key: bool = True
    fault: FaultPlan = Field(default_factory=FaultPlan)

    @field_validator("patterns")
    @classmethod
    def patterns_are_unique(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("patterns must not repeat")
        return value

    @model_validator(mode="after")
    def retry_cap_covers_base(self) -> "LabRunRequest":
        if self.retry_cap_ms < self.retry_base_ms:
            raise ValueError("retry_cap_ms must be greater than or equal to retry_base_ms")
        return self


class AttemptRecord(BaseModel):
    number: int
    start_ms: float
    duration_ms: float
    fault: str | None
    result: str
    breaker_state: BreakerState
    in_flight: int
    backoff_ms: float | None
    committed: bool


class RequestRecord(BaseModel):
    index: int
    arrival_ms: float
    completed_ms: float
    latency_ms: float
    outcome: Outcome
    final_error: str | None
    attempts: list[AttemptRecord]
    retries: int
    fallback_source: str | None
    answer: str | None
    ticket: str | None


class BreakerTransition(BaseModel):
    at_ms: float
    from_state: BreakerState
    to_state: BreakerState
    request_index: int


class LabSummary(BaseModel):
    total: int
    succeeded: int
    recovered: int
    degraded: int
    failed: int
    unknown_outcome: int
    served_rate: float
    answered_rate: float
    attempts: int
    retries: int
    fast_fails: int
    bulkhead_rejections: int
    breaker_opens: int
    latency_p50_ms: float
    latency_p95_ms: float
    latency_p99_ms: float
    throughput_rps: float
    side_effect_commits: int
    duplicate_commits: int
    faults_injected: int


class LabRun(BaseModel):
    id: UUID
    tenant_id: str
    caller_id: str
    correlation_id: str
    purpose: str
    contract: str = CONTRACT_VERSION
    status: Literal["completed"] = "completed"
    settings: dict[str, Any]
    summary: LabSummary
    requests: list[RequestRecord]
    breaker_transitions: list[BreakerTransition]
    trace_id: str
    created_at: datetime
    completed_at: datetime


class LabRunSummary(BaseModel):
    id: UUID
    fault_kind: FaultKind
    patterns: list[str]
    requests: int
    served_rate: float
    breaker_opens: int
    unknown_outcome: int
    created_at: datetime


class FaultInfo(BaseModel):
    kind: str
    title: str
    module: str
    simulates: str
    pattern_that_responds: str


class PatternInfo(BaseModel):
    name: str
    module: str
    activates_on: str
    recovers_by: str
