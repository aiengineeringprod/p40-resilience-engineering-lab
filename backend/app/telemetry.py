import json
import logging
import os
from datetime import UTC, datetime

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter, Histogram

SERVICE = "p40-resilience-engineering-lab"
tracer = trace.get_tracer(SERVICE, "1.0.0")
audit_log = logging.getLogger("p40.audit")

runs = Counter("p40_runs", "Fault-injection runs by outcome of the run", ["fault", "status"])
outcomes = Counter("p40_request_outcomes", "Request outcomes", ["outcome"])
attempts = Counter("p40_attempts", "Attempt results", ["result"])
breaker_transitions = Counter("p40_breaker_transitions", "Breaker state changes", ["to_state"])
bulkhead_rejections = Counter("p40_bulkhead_rejections", "Attempts shed by the bulkhead")
fallbacks = Counter("p40_fallbacks", "Degraded answers served", ["source"])
run_duration = Histogram(
    "p40_run_wall_seconds",
    "Real wall time to simulate one run",
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2),
)


def audit(action: str, principal, resource: str, outcome: str, request_id: str) -> None:
    """Structured audit event: who did what to which resource, and the result. No request content."""
    audit_log.info(
        json.dumps(
            {
                "ts": datetime.now(UTC).isoformat(),
                "action": action,
                "tenant_id": principal.tenant_id,
                "caller_id": principal.caller_id,
                "resource": resource,
                "outcome": outcome,
                "request_id": request_id,
            },
            sort_keys=True,
        )
    )


def configure_tracing() -> TracerProvider:
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    provider = TracerProvider(resource=Resource.create({"service.name": SERVICE}))
    trace.set_tracer_provider(provider)
    if not endpoint:
        return provider
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces"))
    )
    return provider
