# Architecture

## Components

```text
Browser (React UI, nginx in Compose or Vite in development)
   |  /api, /openapi.json, /docs proxied to the API
   v
FastAPI API (backend/app)
   |-- auth: X-API-Key -> Principal (tenant, caller, role); deny by default
   |-- run endpoint: validate -> bind scope -> idempotency -> run_lab -> persist -> audit
   |
   |-- resilience/lab.py      one seeded run; loops over requests in arrival order
   |     |-- resilience/stack.py    one request through the enabled patterns
   |     |     |-- patterns/bulkhead.py, circuit_breaker.py, timeout.py, retry.py, fallback.py
   |     |     |-- faults/ (inject: window and rate, then one module per fault type)
   |     |     |-- agent.py       fixture ticket agent: idempotency honoured or not
   |     |-- analysis.py           percentiles and summary (pure)
   v
PostgreSQL 16 (Compose) / PostgreSQL 17 (native verification)
   table lab_runs: one row per run; unique (tenant, idempotency key); JSONB record
```

No model, cloud or network call is made. The dependency is `agent.py`.

## Request pipeline (per attempt)

1. Deadline check. Stop with `deadline_exceeded` if the request deadline has passed.
2. Attempt budget check. Stop with `budget_exhausted` if the run's attempts are spent.
3. Bulkhead admission (when enabled). Full compartment: `bulkhead_full`, no dependency call.
4. Breaker admission (when enabled). Open: `circuit_open`, no dependency call. Half-open admits one probe.
5. Dependency call. Fault injection decides the effect. The attempt timeout caps the wait.
6. Bookkeeping: bulkhead occupancy, breaker record (dependency attempts only).
7. Idempotency rule for failures that may have committed (ADR 0002).
8. Retry rule: retryable categories only, within the count, and only if the next attempt starts
   before the deadline. Backoff is full jitter.
9. Resolution: `succeeded`, `recovered`, `degraded` (fallback), `failed`, or `unknown_outcome`.

## Sequence of the default outage

- Requests 5 to 14 face 503 rejections. The breaker opens after three consecutive failures.
- While open, attempts fail fast as `circuit_open` (no dependency call) and back off.
- Requests with no usable reply receive a degraded answer, reported as degraded.
- After the window ends and the open interval passes, the next half-open probe (request 16 in the
  default run) succeeds and the breaker closes. Later requests succeed.

The run summary and the breaker transition list show this sequence. The integration of these steps
is tested in `tests/unit/test_lab.py::test_default_outage_opens_the_breaker_and_recovers_after_the_window`.

## Data and contracts

- Request: `LabRunRequest` (extra fields forbidden, every knob bounded). Contract `p40.v1`.
- Response: `LabRun` with settings echo, summary, per-request attempts, breaker transitions, trace id.
- Errors: `{"error": {"code", "message"}, "request_id"}`. Taxonomy at `GET /api/v1/taxonomy`.
- Idempotency: `Idempotency-Key` header. Same key and payload: 200 with the stored record.
  Same key, different payload: 409.

## Threat model (summary)

| Threat (STRIDE) | Scenario | Control | Residual risk |
|---|---|---|---|
| Spoofing | A body names another tenant | Tenant and caller bound to the credential; mismatch is 403 | Key theft grants the key's tenant |
| Tampering | A client alters a stored run | Runs are written by the service only; no update endpoint | Database access is not controlled here |
| Repudiation | A run is disputed | Structured audit event per run (actor, resource, outcome, request id) | Audit is logs only; no tamper-evident store |
| Information disclosure | Source or keys read through the code endpoint | Allowlist of modules; no config or env files; traversal refused | The allowlist must be reviewed when modules are added |
| Denial of service | Huge run requested | Requests <= 200, attempt budget, deadline, bounded retries | No rate limiting per key |
| Elevation of privilege | A viewer starts a run | Deny-by-default role gate; viewers cannot run | Role assignment is static configuration |

Untrusted content: the lab does not ingest documents or tool output. Request text (purpose,
correlation id) is stored as provided, bounded in length, and never echoed in validation errors.

## Observability

- `GET /metrics` (operator only): `p40_request_outcomes_total`, `p40_attempts_total`,
  `p40_breaker_transitions_total`, `p40_bulkhead_rejections_total`, `p40_fallbacks_total`, `p40_runs_total`.
- One OpenTelemetry span per run (`lab.run`) with fault kind, requests and served rate. Exported when
  `OTEL_EXPORTER_OTLP_ENDPOINT` is set. Compose includes a Jaeger service on 127.0.0.1:16640.
- Audit events are JSON log lines with action, tenant, caller, resource, outcome and request id.
  They never contain request bodies.

## Deliberate limits

- Virtual time and a fixture dependency. Latency numbers document the protection logic only.
- No load test and no benchmark. The PRD requires a declared workload for those; none is claimed.
- The bulkhead is an approximation (ADR 0001).
- The breaker is per run, not shared across processes.
- Azure is not reached. `deploy/azure` is a template and was not deployed or compiled.
