import { describe, expect, test } from "vitest";
import {
  ALL_PATTERNS, attemptStage, breakerTone, buildRunRequest, DEFAULT_FORM, flattenSteps, formatMs, nextReveal,
  outcomeLabel, outcomeTone, percent, resultLabel, tallyOutcomes, validateForm, visibleRequests,
} from "./logic";
import type { AttemptRecord, LabRun } from "./types";

const attempt = (number: number, result: string, extra: Partial<AttemptRecord> = {}): AttemptRecord => ({
  number, start_ms: number * 100, duration_ms: 30, fault: result === "ok" ? null : "error", result,
  breaker_state: "closed", in_flight: 0, backoff_ms: null, committed: result === "ok", ...extra,
});

// Two requests: request 0 needs a retry and recovers, request 1 is refused by the breaker and degrades.
const run = {
  id: "run-1",
  settings: { patterns: ALL_PATTERNS, fault: { kind: "error" }, seed: 7 },
  summary: { total: 2 },
  breaker_transitions: [{ at_ms: 200, from_state: "closed", to_state: "open", request_index: 0 }],
  requests: [
    {
      index: 0, arrival_ms: 0, completed_ms: 160, latency_ms: 160, outcome: "recovered", final_error: null, retries: 1,
      attempts: [attempt(1, "unavailable", { backoff_ms: 20 }), attempt(2, "ok", { start_ms: 150 })],
      fallback_source: null, answer: "Created ticket TKT-0001.", ticket: "TKT-0001",
    },
    {
      index: 1, arrival_ms: 100, completed_ms: 100, latency_ms: 0, outcome: "degraded", final_error: "circuit_open", retries: 0,
      attempts: [attempt(1, "circuit_open", { breaker_state: "open" })],
      fallback_source: "last_good", answer: "Degraded: answered from request 0.", ticket: null,
    },
  ],
} as unknown as LabRun;

describe("request building", () => {
  test("maps the form to the API contract in snake case", () => {
    const body = buildRunRequest(DEFAULT_FORM, { tenant_id: "t", caller_id: "c", role: "engineer" }, "drill", "A purpose");
    expect(body).toMatchObject({
      tenant_id: "t", caller_id: "c", purpose: "A purpose", correlation_id: "drill", seed: 7, requests: 40,
      breaker_failure_threshold: 3, bulkhead_limit: 4, honour_idempotency_key: true,
      fault: { kind: "error", rate: 1, window_start: 5, window_end: 15, error_status: 503 },
    });
    expect(body.patterns).toEqual(ALL_PATTERNS);
  });

  test("the default form is valid and covers all five patterns", () => {
    expect(validateForm(DEFAULT_FORM)).toBeNull();
    expect(ALL_PATTERNS).toHaveLength(5);
  });

  test.each([
    [{ windowStart: 10, windowEnd: 4 }, "The fault window must end after it starts."],
    [{ requests: 0 }, "Requests must be between 1 and 200."],
    [{ requests: 201 }, "Requests must be between 1 and 200."],
    [{ rate: 1.5 }, "The fault rate must be between 0 and 1."],
    [{ maxRetries: 6 }, "Retries are capped at five."],
  ])("refuses an out-of-range form %#", (changes, message) => {
    expect(validateForm({ ...DEFAULT_FORM, ...changes })).toBe(message);
  });
});

describe("labels and tones", () => {
  test("every category the API can return has a readable label", () => {
    for (const category of ["ok", "unavailable", "rate_limit", "dependency_timeout", "partial_response", "circuit_open", "bulkhead_full", "unknown_remote_outcome", "deadline_exceeded", "budget_exhausted"]) {
      expect(resultLabel(category)).not.toBe(category);
    }
    expect(resultLabel("something_new")).toBe("something_new");
  });

  test("every outcome has a label and a tone", () => {
    const outcomes = ["succeeded", "recovered", "degraded", "failed", "unknown_outcome"] as const;
    for (const outcome of outcomes) {
      expect(outcomeLabel(outcome).length).toBeGreaterThan(3);
      expect(["good", "info", "warn", "bad"]).toContain(outcomeTone(outcome));
    }
    expect(outcomeTone("unknown_outcome")).toBe("bad");
    expect(outcomeTone("degraded")).toBe("warn");
  });

  test("each breaker state has its own visual class", () => {
    expect(breakerTone("closed").className).toBe("breaker-closed");
    expect(breakerTone("open").className).toBe("breaker-open");
    expect(breakerTone("half_open").className).toBe("breaker-half");
    expect(breakerTone("n/a").className).toBe("breaker-none");
  });

  test("attempts stop at the node that ended them", () => {
    expect(attemptStage(attempt(1, "bulkhead_full"))).toBe(1);
    expect(attemptStage(attempt(1, "circuit_open"))).toBe(2);
    expect(attemptStage(attempt(1, "unavailable"))).toBe(3);
    expect(attemptStage(attempt(1, "ok"))).toBe(5);
  });

  test("percent and milliseconds format for people", () => {
    expect(percent(0.725)).toBe("73%");
    expect(formatMs(400)).toBe("400 ms");
    expect(formatMs(1500)).toBe("1.50 s");
  });
});

describe("animation frames", () => {
  test("one step per attempt, in order", () => {
    const steps = flattenSteps(run);
    expect(steps.map((step) => step.attempt.result)).toEqual(["unavailable", "ok", "circuit_open"]);
    expect(steps.map((step) => step.lastOfRequest)).toEqual([false, true, true]);
  });

  test("a request has no outcome until its last attempt is shown", () => {
    const steps = flattenSteps(run);
    const halfway = visibleRequests(steps, 1);
    expect(halfway).toHaveLength(1);
    expect(halfway[0].outcome).toBeNull();
    expect(halfway[0].attempts).toHaveLength(1);

    const finished = visibleRequests(steps, 2);
    expect(finished[0].outcome).toBe("recovered");
    expect(finished[0].attempts).toHaveLength(2);
    expect(finished).toHaveLength(1); // request 1 has not started yet
  });

  test("a full reveal shows every request with its outcome and fallback source", () => {
    const views = visibleRequests(flattenSteps(run), 3);
    expect(views.map((view) => view.outcome)).toEqual(["recovered", "degraded"]);
    expect(views[1].fallbackSource).toBe("last_good");
    expect(tallyOutcomes(views)).toMatchObject({ recovered: 1, degraded: 1, failed: 0 });
  });

  test("reveal moves one step at a time and stops at the end", () => {
    expect(nextReveal(0, 3)).toBe(1);
    expect(nextReveal(3, 3)).toBe(3);
    expect(nextReveal(9, 3)).toBe(3);
  });

  test("nothing is shown before the first step", () => {
    expect(visibleRequests(flattenSteps(run), 0)).toEqual([]);
    expect(flattenSteps(undefined)).toEqual([]);
  });
});
