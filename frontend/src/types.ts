// Mirrors the backend contract (p40.v1). Keep these in step with backend/app/contracts.py.
export type Role = "viewer" | "engineer" | "operator";
export type FaultKind = "none" | "latency" | "error" | "timeout" | "partial";
export type Pattern = "timeout" | "retry" | "breaker" | "bulkhead" | "fallback";
export type Outcome = "succeeded" | "recovered" | "degraded" | "failed" | "unknown_outcome";
export type BreakerState = "closed" | "open" | "half_open" | "n/a";

export interface Session { tenant_id: string; caller_id: string; role: Role }
export interface TaxonomyEntry { category: string; retryable: boolean; http_status: number; meaning: string }
export interface FaultInfo { kind: string; title: string; module: string; simulates: string; pattern_that_responds: string }
export interface PatternInfo { name: string; module: string; activates_on: string; recovers_by: string }
export interface Catalog { faults: FaultInfo[]; patterns: PatternInfo[] }
export interface ApiOperation { path: string; method: string; summary: string }

export interface AttemptRecord {
  number: number; start_ms: number; duration_ms: number; fault: string | null; result: string;
  breaker_state: BreakerState; in_flight: number; backoff_ms: number | null; committed: boolean;
}

export interface RequestRecord {
  index: number; arrival_ms: number; completed_ms: number; latency_ms: number; outcome: Outcome;
  final_error: string | null; attempts: AttemptRecord[]; retries: number;
  fallback_source: string | null; answer: string | null; ticket: string | null;
}

export interface BreakerTransition { at_ms: number; from_state: BreakerState; to_state: BreakerState; request_index: number }

export interface LabSummary {
  total: number; succeeded: number; recovered: number; degraded: number; failed: number; unknown_outcome: number;
  served_rate: number; answered_rate: number; attempts: number; retries: number; fast_fails: number;
  bulkhead_rejections: number; breaker_opens: number; latency_p50_ms: number; latency_p95_ms: number;
  latency_p99_ms: number; throughput_rps: number; side_effect_commits: number; duplicate_commits: number;
  faults_injected: number;
}

export interface LabRun {
  id: string; tenant_id: string; caller_id: string; correlation_id: string; purpose: string; contract: string;
  status: string; settings: { patterns: Pattern[]; fault: { kind: FaultKind } } & Record<string, unknown>;
  summary: LabSummary; requests: RequestRecord[]; breaker_transitions: BreakerTransition[];
  trace_id: string; created_at: string; completed_at: string;
}

export interface LabRunSummary {
  id: string; fault_kind: FaultKind; patterns: Pattern[]; requests: number; served_rate: number;
  breaker_opens: number; unknown_outcome: number; created_at: string;
}

// The form the lab sends. Kept flat so the logic tests can build and check it without React.
export interface LabForm {
  kind: FaultKind; rate: number; windowStart: number; windowEnd: number; requests: number;
  patterns: Pattern[]; honour: boolean; seed: number; intervalMs: number; deadlineMs: number;
  attemptTimeoutMs: number; maxRetries: number; breakerThreshold: number; breakerOpenMs: number;
  bulkheadLimit: number; attemptBudget: number;
}
