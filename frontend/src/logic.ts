// Pure logic for the lab: request building, animation frames, labels and quiz scoring.
// Kept free of React so it can be unit tested.
import type { AttemptRecord, BreakerState, LabForm, LabRun, Outcome, Pattern, RequestRecord, Session } from "./types";

export const ALL_PATTERNS: Pattern[] = ["timeout", "retry", "breaker", "bulkhead", "fallback"];

export const DEFAULT_FORM: LabForm = {
  kind: "error", rate: 1, windowStart: 5, windowEnd: 15, requests: 40, patterns: [...ALL_PATTERNS],
  honour: true, seed: 7, intervalMs: 100, deadlineMs: 3000, attemptTimeoutMs: 400, maxRetries: 2,
  breakerThreshold: 3, breakerOpenMs: 1000, bulkheadLimit: 4, attemptBudget: 400,
};

// Returns a message when the form would be refused by the API, so the UI can explain before sending.
export function validateForm(form: LabForm): string | null {
  if (form.windowEnd < form.windowStart) return "The fault window must end after it starts.";
  if (form.maxRetries < 0 || form.maxRetries > 5) return "Retries are capped at five.";
  if (form.requests < 1 || form.requests > 200) return "Requests must be between 1 and 200.";
  if (form.rate < 0 || form.rate > 1) return "The fault rate must be between 0 and 1.";
  return null;
}

export function buildRunRequest(form: LabForm, session: Session, correlation: string, purpose: string) {
  return {
    tenant_id: session.tenant_id,
    caller_id: session.caller_id,
    purpose,
    correlation_id: correlation,
    seed: form.seed,
    requests: form.requests,
    arrival_interval_ms: form.intervalMs,
    deadline_ms: form.deadlineMs,
    attempt_timeout_ms: form.attemptTimeoutMs,
    max_retries: form.maxRetries,
    retry_base_ms: 50,
    retry_cap_ms: 800,
    breaker_failure_threshold: form.breakerThreshold,
    breaker_open_ms: form.breakerOpenMs,
    bulkhead_limit: form.bulkheadLimit,
    attempt_budget: form.attemptBudget,
    patterns: form.patterns,
    honour_idempotency_key: form.honour,
    fault: {
      kind: form.kind,
      rate: form.rate,
      window_start: form.windowStart,
      window_end: form.windowEnd,
      latency_ms: 1500,
      error_status: 503,
      hang_ms: 5000,
      post_commit_ratio: 0.5,
    },
  };
}

const RESULT_LABELS: Record<string, string> = {
  ok: "200 created",
  unavailable: "503 unavailable",
  rate_limit: "429 rate limited",
  dependency_timeout: "timeout",
  partial_response: "truncated reply",
  circuit_open: "breaker open",
  bulkhead_full: "bulkhead full",
  unknown_remote_outcome: "unknown outcome",
  deadline_exceeded: "deadline passed",
  budget_exhausted: "budget spent",
};

export function resultLabel(result: string): string {
  return RESULT_LABELS[result] ?? result;
}

export function outcomeLabel(outcome: Outcome): string {
  switch (outcome) {
    case "succeeded": return "Succeeded";
    case "recovered": return "Recovered by retry";
    case "degraded": return "Degraded answer";
    case "failed": return "Failed";
    case "unknown_outcome": return "Unknown outcome";
  }
}

export function outcomeTone(outcome: Outcome): "good" | "info" | "warn" | "bad" {
  switch (outcome) {
    case "succeeded": return "good";
    case "recovered": return "info";
    case "degraded": return "warn";
    case "failed":
    case "unknown_outcome": return "bad";
  }
}

export function breakerTone(state: BreakerState): { label: string; className: string } {
  switch (state) {
    case "closed": return { label: "Closed: calls flow", className: "breaker-closed" };
    case "open": return { label: "Open: calls refused", className: "breaker-open" };
    case "half_open": return { label: "Half-open: one probe", className: "breaker-half" };
    default: return { label: "Not in use", className: "breaker-none" };
  }
}

// Where an attempt ended on the pipeline: 1 bulkhead, 2 breaker, 3 injector or dependency, 5 reply.
export function attemptStage(attempt: AttemptRecord): number {
  if (attempt.result === "bulkhead_full") return 1;
  if (attempt.result === "circuit_open") return 2;
  if (attempt.result === "ok") return 5;
  return 3;
}

export interface Step {
  requestIndex: number;
  attempt: AttemptRecord;
  lastOfRequest: boolean;
  outcome: Outcome;
  finalError: string | null;
  fallbackSource: string | null;
}

// One step per attempt, in the order the stack made them. The animation walks through these.
export function flattenSteps(run: LabRun | undefined): Step[] {
  if (!run) return [];
  return run.requests.flatMap((request: RequestRecord) =>
    request.attempts.map((attempt, position) => ({
      requestIndex: request.index,
      attempt,
      lastOfRequest: position === request.attempts.length - 1,
      outcome: request.outcome,
      finalError: request.final_error,
      fallbackSource: request.fallback_source,
    })));
}

export interface RequestView {
  index: number;
  attempts: AttemptRecord[];
  outcome: Outcome | null;
  finalError: string | null;
  fallbackSource: string | null;
}

// The requests as they look after `revealed` steps. A request has an outcome only once its last attempt is shown.
export function visibleRequests(steps: Step[], revealed: number): RequestView[] {
  const views: RequestView[] = [];
  for (const step of steps.slice(0, Math.max(0, revealed))) {
    let view = views.find((item) => item.index === step.requestIndex);
    if (!view) {
      view = { index: step.requestIndex, attempts: [], outcome: null, finalError: null, fallbackSource: null };
      views.push(view);
    }
    view.attempts.push(step.attempt);
    if (step.lastOfRequest) {
      view.outcome = step.outcome;
      view.finalError = step.finalError;
      view.fallbackSource = step.fallbackSource;
    }
  }
  return views;
}

export function nextReveal(current: number, total: number): number {
  return Math.min(total, current + 1);
}

export function tallyOutcomes(views: RequestView[]): Record<Outcome, number> {
  const tally: Record<Outcome, number> = { succeeded: 0, recovered: 0, degraded: 0, failed: 0, unknown_outcome: 0 };
  for (const view of views) {
    if (view.outcome) tally[view.outcome] += 1;
  }
  return tally;
}

export function percent(fraction: number): string {
  return `${Math.round(fraction * 100)}%`;
}

export function formatMs(ms: number): string {
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

// Quiz scoring. Only the selected option of each question counts; unanswered questions score zero.
export function scoreQuiz(questions: { correct: number }[], answers: Record<number, number>): number {
  return questions.filter((question, index) => answers[index] === question.correct).length;
}

export function allAnswered(questionCount: number, answers: Record<number, number>): boolean {
  return Object.keys(answers).length === questionCount;
}
