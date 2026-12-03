import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Activity, FastForward, Play, RotateCcw, Send, ShieldCheck, Zap } from "lucide-react";
import {
  ALL_PATTERNS, attemptStage, breakerTone, flattenSteps, formatMs, nextReveal, outcomeLabel, outcomeTone,
  percent, resultLabel, tallyOutcomes, validateForm, visibleRequests,
} from "./logic";
import type { RequestView, Step } from "./logic";
import type { BreakerState, FaultKind, LabForm, LabRun, Pattern } from "./types";

export const STEP_INTERVAL_MS = 140;
const NODES = ["Client", "Bulkhead", "Breaker", "Fault injector", "Fixture agent"];
const NODE_X = [70, 245, 420, 595, 770];
const STAGE_NODE: Record<number, number> = { 1: 1, 2: 2, 3: 3, 5: 4 };

export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

// Walks the recorded steps one attempt at a time. Reduced motion jumps straight to the end.
export function useReveal(total: number, runKey: string): [number, () => void, () => void] {
  const [revealed, setRevealed] = useState(0);
  useEffect(() => {
    setRevealed(prefersReducedMotion() ? total : 0);
  }, [runKey, total]);
  useEffect(() => {
    if (revealed >= total) return undefined;
    const timer = window.setInterval(() => setRevealed((current) => nextReveal(current, total)), STEP_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [revealed, total]);
  return [revealed, () => setRevealed(total), () => setRevealed(0)];
}

export function PipelineStage({ step, kind }: { step: Step | undefined; kind: FaultKind }) {
  const stage = step ? attemptStage(step.attempt) : 0;
  const endNode = step ? STAGE_NODE[stage] ?? 0 : 0;
  const reduced = prefersReducedMotion();
  const refused = step?.attempt.result === "bulkhead_full" || step?.attempt.result === "circuit_open";
  return <figure className="card pipeline-figure" aria-label="Request pipeline">
    <svg viewBox="0 0 860 210" role="img" aria-labelledby="pipeline-title">
      <title id="pipeline-title">A request passes the bulkhead, the breaker and the fault injector before the fixture agent. The animated dot shows the last attempt.</title>
      {step && <g key={`attempt-${step.requestIndex}-${step.attempt.number}-${step.attempt.start_ms}`}>
        <circle cx={NODE_X[0]} cy={101} r={8} className={refused ? "pipe-dot refused" : "pipe-dot"}>
          {!reduced && <animate attributeName="cx" from={NODE_X[0]} to={NODE_X[endNode]} dur="0.5s" fill="freeze" />}
        </circle>
      </g>}
      {NODES.map((label, index) => {
        const passed = step !== undefined && index <= endNode;
        const active = step !== undefined && index === endNode;
        const cls = active ? (refused ? "node-refused" : step.attempt.result === "ok" ? "node-ok" : "node-fault")
          : passed ? "node-passed" : "node-idle";
        return <g key={label}>
          <rect x={NODE_X[index] - 62} y={70} width={124} height={62} rx={12} className={`pipe-node ${cls}`} />
          <text x={NODE_X[index]} y={98} textAnchor="middle" className="svg-label">{label}</text>
          <text x={NODE_X[index]} y={118} textAnchor="middle" className="svg-caption">
            {index === 2 && step ? breakerTone(step.attempt.breaker_state).label.split(":")[0] : ""}
            {index === 1 && step ? `in flight ${step.attempt.in_flight}` : ""}
          </text>
        </g>;
      })}
      {NODE_X.slice(0, -1).map((x, index) => <line key={`line-${index}`} x1={x + 62} y1={101} x2={NODE_X[index + 1] - 62} y2={101} className="pipe-track" />)}
      {step?.attempt.fault && <g>
        <text x={NODE_X[3]} y={58} textAnchor="middle" className="fault-tag">fault: {step.attempt.fault}</text>
      </g>}
      <text x={430} y={176} textAnchor="middle" className="svg-caption">
        {step ? `request ${step.requestIndex}, attempt ${step.attempt.number}: ${resultLabel(step.attempt.result)}` : "Start a run to watch each attempt move through the stack"}
      </text>
      <text x={430} y={196} textAnchor="middle" className="svg-caption">Fault type: {kind}</text>
    </svg>
    <figcaption>Each dot is one attempt. A refused attempt stops at the node that refused it, and no dependency call is made.</figcaption>
  </figure>;
}

export function RequestTimeline({ views, total }: { views: RequestView[]; total: number }) {
  return <section aria-label="Request timeline" className="card timeline-card">
    <div className="card-heading"><div><span className="eyebrow">02 / PER REQUEST</span><h2>Attempts, retries and outcomes</h2></div>
      <span className="muted small">{views.length} of {total} shown</span></div>
    <ol className="request-list" aria-label="Request outcomes">
      {views.map((view) => <li key={view.index} className="request-row">
        <span className="request-id">#{String(view.index).padStart(2, "0")}</span>
        <div className="attempt-chips">{view.attempts.map((attempt) => <span
          key={attempt.number} className={`attempt-chip ${attempt.result === "ok" ? "chip-ok" : "chip-bad"}`}
          title={`attempt ${attempt.number}, ${formatMs(attempt.duration_ms)}`}>{resultLabel(attempt.result)}</span>)}</div>
        <span className="retry-count">{view.attempts.filter((item) => item.backoff_ms !== null).length} retries</span>
        {view.outcome ? <span className={`outcome-pill tone-${outcomeTone(view.outcome)}`}>{outcomeLabel(view.outcome)}</span>
          : <span className="outcome-pill tone-pending">in progress</span>}
      </li>)}
    </ol>
  </section>;
}

export function BreakerPanel({ state, transitions, requestIndex }: {
  state: BreakerState; transitions: LabRun["breaker_transitions"]; requestIndex: number;
}) {
  const tone = breakerTone(state);
  const seen = transitions.filter((item) => item.request_index <= requestIndex);
  return <section className="card breaker-panel" aria-label="Circuit breaker state">
    <span className="eyebrow">03 / BREAKER</span>
    <div className={`breaker-light ${tone.className}`} role="status" aria-live="polite">{tone.label}</div>
    <ol className="transition-list" aria-label="Breaker transitions so far">
      {seen.length === 0 ? <li className="muted small">No transitions yet.</li> : seen.map((item, index) =>
        <li key={`${item.at_ms}-${index}`}>{item.from_state} to {item.to_state} <span className="muted small">at {formatMs(item.at_ms)}, request {item.request_index}</span></li>)}
    </ol>
  </section>;
}

export function Tally({ views }: { views: RequestView[] }) {
  const tally = tallyOutcomes(views);
  const done = views.filter((view) => view.outcome !== null).length || 1;
  const rows: [string, number, string][] = [
    ["Succeeded", tally.succeeded, "good"], ["Recovered by retry", tally.recovered, "info"],
    ["Degraded answer", tally.degraded, "warn"], ["Failed", tally.failed, "bad"], ["Unknown outcome", tally.unknown_outcome, "bad"],
  ];
  return <div className="tally" aria-label="Pass and fail by outcome">
    {rows.map(([label, count, tone]) => <div key={label} className="tally-row">
      <span>{label}</span><div className="tally-bar"><span className={`tone-bg-${tone}`} style={{ width: `${(count / done) * 100}%` }} /></div><strong>{count}</strong>
    </div>)}
  </div>;
}

export function LabControls({ form, setForm, canRun, busy, purpose, setPurpose, correlation, setCorrelation, onRun, message }: {
  form: LabForm; setForm: (next: LabForm) => void; canRun: boolean; busy: boolean;
  purpose: string; setPurpose: (value: string) => void; correlation: string; setCorrelation: (value: string) => void;
  onRun: () => void; message: string | null;
}) {
  const update = <K extends keyof LabForm>(key: K, value: LabForm[K]) => setForm({ ...form, [key]: value });
  const togglePattern = (pattern: Pattern) => update("patterns", form.patterns.includes(pattern)
    ? form.patterns.filter((item) => item !== pattern) : [...form.patterns, pattern]);
  const num = (value: string) => Number(value);
  return <article className="card configuration">
    <div className="card-heading"><div><span className="eyebrow">01 / CONFIGURE AND RUN</span><h2>Fault-injection run</h2></div><Send size={20} className="teal" /></div>
    <div className="form-grid">
      <label>Fault type<select aria-label="Fault type" value={form.kind} onChange={(event) => update("kind", event.target.value as FaultKind)}>
        <option value="none">none (healthy)</option><option value="latency">latency</option><option value="error">error (503/429)</option>
        <option value="timeout">timeout (hang)</option><option value="partial">partial (truncated)</option></select></label>
      <label>Fault rate<input aria-label="Fault rate" type="number" min={0} max={1} step={0.05} value={form.rate} onChange={(event) => update("rate", num(event.target.value))} /></label>
      <label>Window start<input aria-label="Window start" type="number" min={0} max={2000} value={form.windowStart} onChange={(event) => update("windowStart", num(event.target.value))} /></label>
      <label>Window end<input aria-label="Window end" type="number" min={0} max={2000} value={form.windowEnd} onChange={(event) => update("windowEnd", num(event.target.value))} /></label>
      <label>Requests<input aria-label="Requests" type="number" min={1} max={200} value={form.requests} onChange={(event) => update("requests", num(event.target.value))} /></label>
      <label>Seed<input aria-label="Seed" type="number" min={0} value={form.seed} onChange={(event) => update("seed", num(event.target.value))} /></label>
      <label>Request deadline (ms)<input aria-label="Request deadline (ms)" type="number" min={100} value={form.deadlineMs} onChange={(event) => update("deadlineMs", num(event.target.value))} /></label>
      <label>Attempt timeout (ms)<input aria-label="Attempt timeout (ms)" type="number" min={20} value={form.attemptTimeoutMs} onChange={(event) => update("attemptTimeoutMs", num(event.target.value))} /></label>
      <label>Max retries<input aria-label="Max retries" type="number" min={0} max={5} value={form.maxRetries} onChange={(event) => update("maxRetries", num(event.target.value))} /></label>
      <label>Breaker threshold<input aria-label="Breaker threshold" type="number" min={1} max={20} value={form.breakerThreshold} onChange={(event) => update("breakerThreshold", num(event.target.value))} /></label>
      <label>Breaker open (ms)<input aria-label="Breaker open (ms)" type="number" min={10} value={form.breakerOpenMs} onChange={(event) => update("breakerOpenMs", num(event.target.value))} /></label>
      <label>Bulkhead limit<input aria-label="Bulkhead limit" type="number" min={1} max={50} value={form.bulkheadLimit} onChange={(event) => update("bulkheadLimit", num(event.target.value))} /></label>
      <label>Arrival interval (ms)<input aria-label="Arrival interval (ms)" type="number" min={10} value={form.intervalMs} onChange={(event) => update("intervalMs", num(event.target.value))} /></label>
    </div>
    <fieldset className="pattern-toggles"><legend>Resilience patterns</legend>
      {ALL_PATTERNS.map((pattern) => <label key={pattern} className="toggle">
        <input type="checkbox" aria-label={`Pattern ${pattern}`} checked={form.patterns.includes(pattern)} onChange={() => togglePattern(pattern)} />{pattern}</label>)}
    </fieldset>
    <label className="toggle"><input type="checkbox" aria-label="Dependency honours Idempotency-Key" checked={form.honour} onChange={(event) => update("honour", event.target.checked)} />
      Dependency honours Idempotency-Key</label>
    <label className="purpose-label">Purpose<input aria-label="Purpose" value={purpose} minLength={5} maxLength={200} onChange={(event) => setPurpose(event.target.value)} /></label>
    <label className="purpose-label">Correlation ID<input aria-label="Correlation ID" value={correlation} maxLength={64} onChange={(event) => setCorrelation(event.target.value)} /></label>
    <div className="boundary-note"><ShieldCheck size={15} /><p>The lab is a fixture. Faults are simulated in virtual time, so no real delay, network call or model call happens.</p></div>
    {message && <p className="form-message" role="alert">{message}</p>}
    <button className="primary send-button" disabled={!canRun || busy || !purpose.trim() || validateForm(form) !== null} onClick={onRun}>
      <Play size={13} /> {busy ? "Running..." : "Run fault injection"}</button>
    {!canRun && <p className="muted small">Your role can read runs but not start them.</p>}
  </article>;
}

export function LabStage({ run, label }: { run: LabRun; label: ReactNode }) {
  const steps = flattenSteps(run);
  const [revealed, skip, restart] = useReveal(steps.length, run.id);
  const views = visibleRequests(steps, revealed);
  const current = revealed > 0 ? steps[revealed - 1] : undefined;
  const breaker: BreakerState = current ? current.attempt.breaker_state : "closed";
  const done = revealed >= steps.length;
  return <section className="lab-stage" aria-label="Animated fault run">
    <div className="stage-controls">
      <span className="eyebrow">{label}</span>
      <div className="button-row">
        <button className="secondary" onClick={restart} disabled={revealed === 0}><RotateCcw size={14} /> Replay</button>
        <button className="secondary" onClick={skip} disabled={done}><FastForward size={14} /> Skip to end</button>
        <span className="muted small">{done ? "Run complete" : `Attempt ${revealed} of ${steps.length}`}</span>
      </div>
    </div>
    <PipelineStage step={current} kind={run.settings.fault.kind} />
    <div className="stage-grid">
      <RequestTimeline views={views} total={run.summary.total} />
      <div className="stage-side">
        <BreakerPanel state={breaker} transitions={run.breaker_transitions} requestIndex={current?.requestIndex ?? -1} />
        <section className="card" aria-label="Outcome tally"><span className="eyebrow">04 / OUTCOMES</span><Tally views={views} /></section>
        <section className="card" aria-label="Run evidence">
          <span className="eyebrow">05 / EVIDENCE</span>
          <dl className="evidence-list">
            <dt>Served rate</dt><dd>{percent(run.summary.served_rate)}</dd>
            <dt>Answered rate</dt><dd>{percent(run.summary.answered_rate)}</dd>
            <dt>p95 latency</dt><dd>{formatMs(run.summary.latency_p95_ms)}</dd>
            <dt>Retries</dt><dd>{run.summary.retries}</dd>
            <dt>Fast fails</dt><dd>{run.summary.fast_fails}</dd>
            <dt>Side-effect commits</dt><dd>{run.summary.side_effect_commits} ({run.summary.duplicate_commits} duplicate)</dd>
          </dl>
        </section>
      </div>
    </div>
  </section>;
}

export default function LabView(props: {
  form: LabForm; setForm: (next: LabForm) => void; canRun: boolean; busy: boolean; purpose: string;
  setPurpose: (value: string) => void; correlation: string; setCorrelation: (value: string) => void;
  onRun: () => void; run: LabRun | null; message: string | null;
}) {
  const { run, ...controls } = props;
  return <section className="fade-in">
    <div className="page-title"><div><span className="eyebrow">PROJECT 40 / RELIABILITY</span><h1>Inject the fault. Watch the protection respond.</h1>
      <p>Choose a fault in front of the fixture agent, then choose which resilience patterns protect it. Each attempt is animated, with the breaker state, retries and the outcome.</p></div>
      <span className="chapter-tag"><Zap size={14} /> Chapter 31</span></div>
    <div className="lab-grid">
      <LabControls {...controls} message={props.message ?? validateForm(props.form)} />
      <article className="card evidence-panel">
        <div className="card-heading"><div><span className="eyebrow">LATEST RUN</span><h2>{run ? run.settings.fault.kind + " fault" : "No run yet"}</h2></div></div>
        {run ? <div className="mini-metrics">
          <div><strong>{percent(run.summary.served_rate)}</strong><span>served</span></div>
          <div><strong>{run.summary.breaker_opens}</strong><span>breaker opens</span></div>
          <div><strong>{run.summary.retries}</strong><span>retries</span></div>
        </div> : <div className="empty"><Activity /><h3>Nothing run yet.</h3>
          <p>Run the default outage to see the breaker open, the retries back off, the fallback answer, and recovery once the window closes.</p></div>}
        {run && <p className="muted small">Run {run.id.slice(0, 8)} | seed {String(run.settings.seed)} | trace {run.trace_id.slice(0, 8)}</p>}
      </article>
    </div>
    {run && <LabStage key={run.id} run={run} label="06 / ANIMATED RUN" />}
  </section>;
}

export type { RequestView };
