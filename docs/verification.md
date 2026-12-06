# Verification

## Current fixture container release (2026-12-06)

The isolated Compose runner passed configuration, image builds, service readiness,
HTTP/OpenAPI/Swagger smoke checks, **116 backend, 22 frontend and 3 browser tests**,
with no skips and successful owned-stack cleanup. Seven working README-linked
captures were refreshed. Browser tests check 40 request outcomes, breaker-state
evidence, actual animation progression when motion is allowed, live source and
API content, and grading of at least seven questions. The screenshot scenario is
mandatory and includes the comparison with retry and breaker disabled.

Evidence: [`results.json`](../../../quality/ci-checks/p40-browser-release/results.json).
Repeat from the project root:

```bash
python3 .github/scripts/compose_ci.py --project-id p40 --browser
```

This is source-fingerprinted fixture worktree evidence using temporary engineer
credentials and databases. It is not clean-checkout reproduction, hosted Actions,
live Azure, real upstream fault injection, verified collector delivery, sustained
capacity or independent acceptance. Existing databases were preserved.

## Historical native verification

This file maps each PRD acceptance criterion and functional requirement to the test that checks it,
then records what was run in the build environment and what was not.

## Environment of this verification

- macOS (Darwin 27), Python 3.14 venv for the backend, Node 26 for the frontend.
- PostgreSQL 17 (Homebrew, native, port 55464). Compose uses PostgreSQL 16 in the container, which
  was not run (see Not verified).
- The Docker engine did not respond to `docker info` (exit code 1). It was not restarted.
  `docker compose config` and `docker compose up --build -d` were therefore **not run**.
- The workspace path contains a colon. Vitest was run from a colon-free mirror copy in the scratch
  folder; Vite's dev server (which rejects colon paths on its allow list) also served the UI from that
  mirror.

## Results

| Check | Command | Result |
|---|---|---|
| Backend, all tests | `pytest` with `TEST_DATABASE_URL` to a `p40_test` database | 116 passed |
| Backend, without a database | `pytest` with no `TEST_DATABASE_URL` | 99 passed, 17 skipped (DB-backed) |
| Frontend unit tests | `vitest run` in the colon-free mirror | 22 passed (2 files) |
| Frontend types | `tsc --noEmit` | passed |
| Frontend build | `vite build` (npm run build runs tsc first) | passed |
| Browser smoke | Playwright `e2e/project.spec.ts` against the live UI and API | 2 passed |
| Screenshots | Playwright `e2e/screenshots.spec.ts` with `P40_SCREENSHOTS=1` | 7 captured |
| OpenAPI export | `GET /openapi.json` to `api/openapi.json` | 9 paths |

## Acceptance criteria (PRD section 12)

| Criterion | Evidence | Status |
|---|---|---|
| Setup and execution from a clean checkout using documented commands | README run paths | **Not verified from a clean checkout.** Native run verified; Compose not run (Docker unresponsive). |
| API contracts and configuration are versioned | `contract: "p40.v1"` on every run; `api/openapi.json`; `test_extra_fields_are_forbidden`, `test_request_count_outside_boundaries_is_rejected` | Verified |
| At least 10 positive, negative and boundary test cases | `tests/unit/test_contracts.py` (17 cases: request count 1/200 accepted, 0/201 rejected, duplicate and unknown patterns, window order, rate bounds, retry cap, tenant pattern, purpose length, smuggled fields) | Verified |
| Authorization and tenant isolation tests pass | `test_missing_or_wrong_key_is_refused`, `test_viewer_can_read_but_not_run`, `test_body_naming_another_tenant_is_refused`, `test_other_tenant_cannot_read_a_run`, `test_other_tenant_list_does_not_include_the_run`, `test_metrics_are_operator_only` (integration); `test_role_gate_denies_by_default`, `test_http_traversal_and_spoofing_are_refused` (adversarial) | Verified |
| Timeout, retry and unknown-outcome behaviour is demonstrated | `test_timeout_pattern_caps_a_slow_attempt`, `test_retry_pattern_bounds_attempts_and_reports_the_final_error`, `test_post_commit_timeout_without_a_key_is_an_unknown_outcome_and_never_retried`, `test_post_commit_timeout_with_a_key_is_retried_without_a_duplicate_commit` (stack); `test_timeout_pattern_fires_only_when_enabled`, `test_unknown_outcome_is_counted_when_the_dependency_cannot_dedupe` (lab) | Verified |
| Traces and operational metrics are queryable | `test_operator_metrics_expose_outcomes_and_breaker_transitions_after_a_run`; OpenTelemetry span `lab.run` in `main.py` | Metrics verified. Trace export to Jaeger **not verified** (no OTLP collector was run). |
| README includes architecture, local run, test, security and troubleshooting | `README.md`, `docs/architecture.md` | Verified by inspection |
| Known limitations and deferred production controls are documented | README "Known limitations"; `docs/architecture.md` "Deliberate limits" | Verified by inspection |

## Functional requirements (PRD section 5)

| Requirement | Evidence |
|---|---|
| 1. Validated request with tenant, caller, purpose, correlation | Contract tests; `test_body_naming_another_tenant_is_refused` |
| 2. Versioned contract execution | `contract` field; OpenAPI; `test_openapi_documents_every_operation` |
| 3. Validate proposals before use | `test_truncated_body_fails_validation`, `test_wrong_shapes_fail_validation`, `test_partial_reply_fails_validation_and_is_retried_only_with_a_key` |
| 4. Deadlines, budgets, retry limits, cancellation | `test_deadline_stops_retries_before_the_next_attempt_starts`, `test_attempt_budget_cancels_the_request_when_spent`, `test_retry_only_for_retryable_categories_and_within_the_limit`, `test_bulkhead_sheds_a_request_when_the_compartment_is_full` |
| 5. Persist state for idempotency, recovery and audit | `test_replay_with_the_same_key_returns_the_same_record`, `test_reused_key_with_a_different_payload_is_a_conflict`. Audit events are emitted (`telemetry.audit`) but no test reads them. |
| 6. Structured result with status, evidence and error codes | `test_engineer_starts_a_run_and_the_run_is_readable`, `test_catalog_and_taxonomy_are_served` |
| 7. Health, readiness and metrics | `test_health_live_and_ready`, `test_operator_metrics_expose_outcomes_and_breaker_transitions_after_a_run` |
| 8. Deterministic fixtures and replayable scenarios | `test_same_seed_and_settings_reproduce_the_same_run`, `test_a_different_seed_changes_the_run` |

## Pattern activation and recovery

Each pattern is shown to fire under its fault and to recover afterwards.

| Pattern | Fault that activates it | Activation test | Recovery test |
|---|---|---|---|
| Circuit breaker | 503 window | `test_breaker_opens_and_fast_fails_the_next_request_without_touching_the_dependency`, `test_breaker_fast_fails_while_open` | `test_default_outage_opens_the_breaker_and_recovers_after_the_window`; `test_successful_probe_closes_the_breaker`; `test_failed_probe_reopens_for_a_full_cool_down` |
| Retry with jittered backoff | 503 and partial replies | `test_retry_pattern_bounds_attempts_and_reports_the_final_error`, `test_retry_recovers_transient_errors_under_a_partial_outage` | `test_retry_recovers_transient_errors_under_a_partial_outage` (recovered outcomes) |
| Bulkhead | latency with a burst | `test_bulkhead_sheds_a_request_when_the_compartment_is_full`, `test_bulkhead_sheds_load_under_a_burst_of_slow_attempts` | `test_bulkhead_frees_slots_when_attempts_end` |
| Timeout | latency and hangs | `test_timeout_pattern_caps_a_slow_attempt`, `test_timeout_pattern_fires_only_when_enabled` | `test_without_the_timeout_pattern_the_slow_attempt_succeeds_late` (the contrast) |
| Fallback | any exhausted stack | `test_fallback_pattern_turns_exhausted_retries_into_a_degraded_answer`, `test_fallback_serves_degraded_answers_only_when_enabled` | `test_fallback_prefers_the_last_good_result_of_this_run` |

Frontend: the animated run is covered by `logic.test.ts` (frame reveal, outcome labels, attempt
stages) and by `e2e/project.spec.ts::animation when motion is allowed`, which waits for the attempt
counter to advance and for "Run complete".

## Evaluation report (measured in this environment, seed 7, virtual time)

These numbers come from the simulator. They document the protection logic and are not production
latency or capacity figures.

| Scenario | Succeeded | Recovered | Degraded | Failed | Unknown | Served | Answered | Breaker opens |
|---|---|---|---|---|---|---|---|---|
| Default outage (503 window, all patterns) | 28 | 1 | 11 | 0 | 0 | 73% | 100% | 1 |
| Same outage, no patterns | 30 | 0 | 0 | 10 | 0 | 75% | 75% | 0 |
| Dependency ignores keys, lost replies | 24 | 0 | 13 | 0 | 3 | 60% | 93% | 1 |

The "no patterns" row serves more strictly than the protected run, because the protected run
serves degraded answers instead of retrying them to success. The answered rate shows the difference:
the protected run answers every request and the unprotected one fails a quarter of them.

## Not verified

- Docker Compose: not run. `docker compose config --quiet` and `docker compose up --build -d` were not executed, so `/health/ready` through nginx was not checked.
- Live Azure: not reached. Fixture mode only. `deploy/azure/main.bicep` was not compiled or deployed.
- Trace export: no OTLP collector or Jaeger was run.
- Load and latency benchmarks: none. No declared workload, no p50/p95/p99 claim beyond virtual time.
- Clean checkout: the setup was not replayed from an empty clone.
- Audit log content: emitted, not asserted by a test.
