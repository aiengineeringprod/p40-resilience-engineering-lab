# P40 | Resilience Engineering Lab

Inject latency, error bursts, hung dependencies and truncated replies in front of a deterministic
fixture agent, then watch circuit breakers, bounded retries with jittered backoff, bulkheads,
timeouts and fallbacks respond. Each run is seeded and replayable, and the UI animates every attempt.

## Run with Docker Compose (primary path)

```sh
cp .env.example .env                      # then replace each value with: openssl rand -hex 32
docker compose up --build -d
curl -fsS http://127.0.0.1:5240/api/v1/session -H "X-API-Key: $(grep ^P40_API_KEY= .env | cut -d= -f2)"
```

- UI: <http://127.0.0.1:5240> (paste `P40_API_KEY` from `.env`)
- API docs: <http://127.0.0.1:5240/docs>, raw spec at `/openapi.json`
- Tracing UI (Jaeger): <http://127.0.0.1:16640>
- Readiness: `/health/ready` on the API (inside the Compose network; the UI proxies `/health/`)
- Tests in containers: `docker compose --profile test run --rm tests` (backend) and
  `docker compose --profile test run --rm ui-tests` (frontend unit tests)

> **Status of this build:** the Docker engine did not respond during verification, so
> `docker compose` was not run. The same services were run natively (see "Local run without Docker").
> See [docs/verification.md](docs/verification.md) for exactly what was and was not checked.

## Screenshots

| Animated outage run | Same faults without retry and breaker |
|---|---|
| ![Animated outage run](docs/screenshots/fault-lab-outage-run.png) | ![Without retry and breaker](docs/screenshots/fault-lab-without-retry-and-breaker.png) |

| Run history | Knowledge base: About |
|---|---|
| ![Run history](docs/screenshots/run-history.png) | ![Knowledge base about](docs/screenshots/knowledge-base-about.png) |

| Code Explained | Check My Understanding |
|---|---|
| ![Code explained](docs/screenshots/code-explained.png) | ![Check my understanding](docs/screenshots/check-my-understanding.png) |

| API Explorer |
|---|
| ![API explorer](docs/screenshots/api-explorer.png) |

## What it demonstrates

- **Fault types** (one module each in `backend/app/resilience/faults/`): `latency`, `errors`,
  `timeouts`, `partial`.
- **Resilience patterns** (one module each in `backend/app/resilience/patterns/`): `circuit_breaker`,
  `retry`, `bulkhead`, `timeout`, `fallback`.
- **Outcomes per request:** `succeeded`, `recovered` (after retry), `degraded` (fallback),
  `failed`, `unknown_outcome` (a lost reply to a write that cannot be deduplicated).
- **Evidence per run:** every attempt with its fault, breaker state, in-flight count and backoff,
  the breaker transitions, the served and answered rates, percentile latency, and side-effect
  commits (with duplicates counted).

The default run injects a 503 window on requests 5 to 14. The breaker opens, requests back off and
degrade, and the breaker closes again through a half-open probe once the window passes.

## Architecture

```text
Browser -> nginx (Compose) or Vite (dev) -> FastAPI
                                             |-- auth, role gate, tenant binding, idempotency
                                             |-- lab: seeded run, virtual time
                                             |     stack: bulkhead -> breaker -> timeout -> fault -> agent
                                             |            retry (jittered) -> fallback
                                             `-- PostgreSQL: one record per run
```

Full detail, the per-attempt pipeline and a STRIDE threat model: [docs/architecture.md](docs/architecture.md).
Decisions: [docs/ADR](docs/ADR).

## Repository layout

```text
backend/app/              FastAPI app, contracts, policy, store, telemetry
backend/app/resilience/   fault injection, patterns, stack, lab runner, analysis, fixture agent
backend/tests/            unit (contracts, faults, patterns, stack, lab, support),
                          integration (API, needs PostgreSQL), adversarial
frontend/src/             React UI: Fault Lab, Run History, Knowledge Base, quiz, API Explorer
frontend/e2e/             Playwright smoke test and screenshot capture
deploy/                   init.sql, Azure Bicep template (not deployed)
docs/                     architecture, verification, ADRs, screenshots
api/openapi.json          exported from the running API
```

## Local run without Docker

Prerequisites: Python 3.11+, Node 22+, PostgreSQL 16 or 17.

```sh
# database
createdb -h 127.0.0.1 -p 55464 p40        # any free port; this build used 55464
# backend
cd backend && python3 -m venv .venv && .venv/bin/pip install -e '.[test]'
export DATABASE_URL="postgresql+asyncpg://USER:PASSWORD@127.0.0.1:55464/p40"
export AUTH_KEYS='{"<P40_API_KEY>":{"tenant_id":"learning-lab","caller_id":"local-engineer","role":"engineer"}}'
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8240
# frontend (from a path without a colon, see Troubleshooting)
cd frontend && npm ci && P40_API_UPSTREAM=http://127.0.0.1:8240 node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5240
```

Open <http://127.0.0.1:5240>, paste the key, and press **Run fault injection**.

## Tests

```sh
# backend (needs a database whose name starts with p40_test)
cd backend && TEST_DATABASE_URL="postgresql+asyncpg://USER:PASSWORD@127.0.0.1:55464/p40_test" .venv/bin/python -m pytest -q
# frontend unit tests and type check
cd frontend && node node_modules/typescript/bin/tsc --noEmit && node node_modules/vitest/vitest.mjs run
# browser tests against the running stack (needs P40_API_KEY)
cd frontend && P40_API_KEY=... P40_BASE_URL=http://127.0.0.1:5240 node node_modules/@playwright/test/cli.js test
# screenshots (opt-in)
cd frontend && P40_API_KEY=... P40_SCREENSHOTS=1 node node_modules/@playwright/test/cli.js test e2e/screenshots.spec.ts
```

Without `TEST_DATABASE_URL` the database-backed tests are skipped and reported as skipped. Results
and counts are in [docs/verification.md](docs/verification.md).

## Security

- Every route requires `X-API-Key`. Keys map to tenant, caller and role in `AUTH_KEYS`. Keys are at
  least 32 characters and must not start with `replace-`.
- Deny by default. Viewers read; engineers and operators run; only operators read `/metrics`.
- A body that names another tenant or caller is refused (403). Tenant never comes from request text.
- The code endpoint serves an allowlist of backend modules. Traversal and config files are refused.
- Idempotency keys make a repeated run return the stored record. A reused key with a different
  payload is a conflict (409).
- Stored records hold the run's settings, outcomes and attempts. They hold no request bodies, keys or
  environment values.
- Secrets live in `.env`, which is git-ignored. `.env.example` contains placeholders only.

Threat model and residual risks: [docs/architecture.md](docs/architecture.md#threat-model-summary).

## Troubleshooting

- **`Vite 403: ... is outside of Vite serving allow list`.** The project path contains a colon
  (`Agentic_AI_Engineering_Production/...`). Run the UI from a copy at a colon-free path. Vitest
  has the same limitation.
- **`ERR_CONNECTION_REFUSED` on `/api/...` after a while.** The API process stopped. Check its log
  and restart it. The UI shows an error banner when a request fails.
- **`401 AUTHENTICATION_REQUIRED`.** The key is missing, wrong, or shorter than 32 characters.
- **`403 ROLE_NOT_PERMITTED`.** You connected with a viewer key. Use the engineer or operator key.
- **`403 TENANT_MISMATCH`.** The body's `tenant_id` or `caller_id` differs from the credential.
- **`409 IDEMPOTENCY_CONFLICT`.** The same `Idempotency-Key` was sent with a different payload. The
  UI always sends a new UUID per run.
- **`/health/ready` returns 503.** PostgreSQL is not reachable with `DATABASE_URL`.
- **`docker compose` hangs or fails.** Check `docker info` first. If the engine does not respond,
  restart Docker Desktop, then retry. Do not run Compose against a stale cluster.
- **`npm run build` complains about paths.** Build from a colon-free path, as above.

## Known limitations and deferred production controls

- **Virtual time and a fixture dependency.** Numbers document protection logic. They are not a
  benchmark, and no load test or declared workload exists.
- **Unknown outcomes are simulated.** A real client cannot see whether a lost write committed. The
  lab uses ground truth to exercise the rule (ADR 0002).
- **Approximate bulkhead.** Admission counts attempts in flight at the arrival instant (ADR 0001).
- **No durable breaker state.** Breakers are per run. A shared breaker needs an external store.
- **No authentication beyond static API keys.** No key rotation, no per-caller quotas, no SSO.
- **Audit is log-only.** Audit events are structured log lines, not a tamper-evident store.
- **Tracing is wired, not verified.** The OpenTelemetry span is created; export to Jaeger was not run.
- **Azure is a template.** `deploy/azure/main.bicep` was not compiled, deployed or tested against
  Azure. No live Azure call was made.
- **No fixtures directory.** Scenario definitions live in code and in the request payload, not in a
  versioned fixtures folder.

## Status

Built and verified natively as described in [docs/verification.md](docs/verification.md). Docker
Compose was not executed in this environment. This is a learning project, not a production
certification.

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
Browser scenarios are not part of this project's baseline CI gate.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p40
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
