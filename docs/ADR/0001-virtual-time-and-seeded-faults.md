# ADR 0001: Virtual time and seeded faults

Status: accepted

## Context
The lab must show breaker opening, probing, closing, retries with backoff and bulkhead shedding.
Real sleeps make such a run slow and flaky, and random faults make a failure impossible to replay.

## Decision
- Time is virtual. Each attempt has a simulated duration, and backoff is a drawn value. The run
  advances a clock variable and never sleeps.
- All randomness comes from one `random.Random(seed)` per run. Fault draws, latency jitter and
  backoff jitter all use it, in a fixed order.
- Fault windows are ranges of request indexes, not wall-clock intervals.

## Consequences
- The same settings and seed reproduce the same attempts, breaker transitions and outcomes.
  `test_same_seed_and_settings_reproduce_the_same_run` depends on this.
- The whole backend suite runs in about a second.
- Virtual latency is not a benchmark. The docs and the UI say so, and the PRD's rule against
  benchmark claims without a dataset and environment is respected.
- The bulkhead admission check is an approximation over virtual instants. It is documented in
  `app/resilience/patterns/bulkhead.py`.
