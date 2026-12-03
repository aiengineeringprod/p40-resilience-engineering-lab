import { BookOpen, CheckCircle2, Code2, Gauge, GitBranch, Layers, ShieldCheck, Timer } from "lucide-react";
import { glossary, sourceModules, tools } from "./knowledge-data";

const moduleCaptions: Record<string, string> = {
  lab: "Runs one seeded scenario: builds the stack, walks the requests in arrival order and summarises the result.",
  stack: "The resilience stack. One request goes through the enabled patterns in order, then the retry rule decides.",
  agent: "The fixture agent. A deterministic ticket service that honours or ignores idempotency keys.",
  analysis: "Pure summary functions: nearest-rank percentiles and the run summary.",
  categories: "Attempt result categories and the single retry rule that applies to each.",
  contracts: "Versioned request, run and result contracts, with bounds on every knob.",
  policy: "The role gate (deny by default) and the tenant scope check on every run.",
  store: "Durable run records with tenant-scoped idempotency keys.",
  main: "FastAPI routes, authentication, role checks, idempotent submission and the allowlisted source endpoint.",
  faults: "Fault injection entry point: the window and rate decide, then one module builds the effect.",
  latency: "Fault type: a correct reply arrives late, after an injected delay.",
  errors: "Fault type: fast HTTP 503 or 429 rejections, before any side effect.",
  timeouts: "Fault type: a hung dependency, with some hangs after a commit.",
  partial: "Fault type: a reply cut in half, so validation fails.",
  circuit_breaker: "Pattern: closed, open and half-open states, with one probe after the cool-down.",
  retry: "Pattern: bounded attempts, full-jitter exponential backoff, retryable categories only.",
  bulkhead: "Pattern: a concurrency limit that sheds the excess attempt at once.",
  timeout: "Pattern: caps how long the caller waits for one attempt.",
  fallback: "Pattern: a degraded answer when no usable reply arrives, never for unknown outcomes.",
};

export function PipelineInfographic() {
  const stages = ["Bulkhead", "Breaker", "Timeout", "Retry", "Fault injector", "Fixture agent"];
  return <figure className="card regression-figure" aria-label="Resilience stack order">
    <svg viewBox="0 0 880 170" role="img" aria-labelledby="stack-title">
      <title id="stack-title">Each attempt passes the bulkhead, the breaker, the timeout and the fault injector before the fixture agent. Failed attempts loop back through the retry rule.</title>
      <path className="flow-track" d="M70 80 H810" />
      <path className="flow-pulse" d="M70 80 H810" />
      {stages.map((label, index) => {
        const x = 70 + index * 148;
        return <g key={label}>
          <rect x={x - 56} y={55} width={112} height={50} rx={10} className={label === "Retry" ? "node-back" : "node-step"} />
          <text x={x} y={85} textAnchor="middle" className="svg-label">{label}</text>
        </g>;
      })}
      <path className="flow-return" d="M262 105 C262 150 218 150 218 105" />
      <text x={240} y={150} textAnchor="middle" className="svg-caption">retryable failure, within count and deadline</text>
      <text x={440} y={24} textAnchor="middle" className="svg-caption">Order of checks for every attempt, left to right</text>
    </svg>
    <figcaption>Admission (bulkhead, breaker) comes first, so refused attempts never touch the dependency. The retry rule decides only after an attempt ends.</figcaption>
  </figure>;
}

export function BreakerInfographic() {
  return <figure className="card regression-figure" aria-label="Breaker state machine">
    <svg viewBox="0 0 880 200" role="img" aria-labelledby="breaker-title">
      <title id="breaker-title">The breaker moves from closed to open after consecutive failures, from open to half-open after the cool-down, and back to closed or open after one probe.</title>
      <rect x={40} y={70} width={170} height={60} rx={12} className="node-step" />
      <text x={125} y={98} textAnchor="middle" className="svg-label">Closed</text>
      <text x={125} y={118} textAnchor="middle" className="svg-caption">calls flow</text>
      <rect x={355} y={70} width={170} height={60} rx={12} className="node-back" />
      <text x={440} y={98} textAnchor="middle" className="svg-label">Open</text>
      <text x={440} y={118} textAnchor="middle" className="svg-caption">calls refused</text>
      <rect x={670} y={70} width={170} height={60} rx={12} className="node-step" />
      <text x={755} y={98} textAnchor="middle" className="svg-label">Half-open</text>
      <text x={755} y={118} textAnchor="middle" className="svg-caption">one probe</text>
      <path className="flow-track" d="M210 90 H350" />
      <text x={280} y={62} textAnchor="middle" className="svg-caption">N consecutive failures</text>
      <path className="flow-track" d="M525 90 H665" />
      <text x={595} y={62} textAnchor="middle" className="svg-caption">cool-down passes</text>
      <path className="flow-return" d="M755 135 C755 185 440 185 440 135" />
      <text x={600} y={180} textAnchor="middle" className="svg-caption">probe fails: open again</text>
      <path className="flow-return" d="M700 70 C700 20 125 20 125 68" />
      <text x={410} y={22} textAnchor="middle" className="svg-caption">probe succeeds: closed</text>
    </svg>
    <figcaption>A breaker changes state only on counted attempts. The probe is one call, which keeps recovery from creating a new overload.</figcaption>
  </figure>;
}

export function BackoffInfographic() {
  const bars = [1, 2, 3, 4, 5];
  return <figure className="card regression-figure" aria-label="Full-jitter backoff ceilings">
    <svg viewBox="0 0 760 210" role="img" aria-labelledby="backoff-title">
      <title id="backoff-title">Backoff ceilings double with each retry until the cap. Each real delay is drawn uniformly from zero up to the ceiling.</title>
      <line x1={70} y1={170} x2={720} y2={170} className="axis" />
      {bars.map((n) => {
        const ceiling = Math.min(800, 50 * 2 ** (n - 1));
        const height = (ceiling / 800) * 130;
        const x = 110 + (n - 1) * 120;
        return <g key={n}>
          <rect x={x} y={170 - height} width={70} height={height} rx={6} className="bar-ceiling" />
          <rect x={x} y={170 - height} width={70} height={height} rx={6} className="bar-draw" />
          <text x={x + 35} y={190} textAnchor="middle" className="svg-caption">retry {n}</text>
          <text x={x + 35} y={170 - height - 8} textAnchor="middle" className="svg-caption">up to {ceiling} ms</text>
        </g>;
      })}
      <text x={380} y={20} textAnchor="middle" className="svg-caption">base 50 ms, cap 800 ms, full jitter</text>
    </svg>
    <figcaption>Every bar is a ceiling. The actual wait is random below it, so retries from many callers spread out instead of arriving together.</figcaption>
  </figure>;
}

export function Architecture() {
  return <div className="architecture" aria-label="Fault flows through the stack to the agent">
    {[["01", "Inject", "Fault window and rate"], ["02", "Protect", "Breaker, bulkhead, timeout"],
      ["03", "Recover", "Bounded retry and probe"], ["04", "Answer", "Success, degraded or unknown"]].map(
      ([number, title, caption], index) => <div className="arch-pair" key={number}>
        <div className={`arch-node node-${index}`}><span>{number}</span><strong>{title}</strong><small>{caption}</small></div>
        {index < 3 && <span className="flow-arrow" aria-hidden="true">&rarr;</span>}
      </div>,
    )}
  </div>;
}

export default function Knowledge({ page, module, setModule, source }: {
  page: string; module: string; setModule: (module: string) => void; source: string;
}) {
  return <section className="fade-in">
    <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE / P40</span>
      <h1>{page}</h1><p>Make failure a controlled experiment, then prove each protection responds and recovers.</p></div>
    {page === "About this Project" && <>
      <article className="hero knowledge-hero"><div><span className="pill">CHAPTER 31 / RELIABILITY</span>
        <h2>Inject the fault.<br />Protect the call.<br />Prove the recovery.</h2>
        <p>The lab puts four kinds of injected fault in front of a deterministic fixture agent: latency, error bursts, hung dependencies and truncated replies. Each request then passes through a circuit breaker, a bounded retry with jittered backoff, a bulkhead, a timeout and a fallback. Every attempt is recorded, so you can see which pattern fired and whether the system came back.</p></div>
        <Gauge size={100} strokeWidth={1} /></article>
      <Architecture />
      <PipelineInfographic />
      <BreakerInfographic />
      <BackoffInfographic />
      <div className="knowledge-grid">
        <article className="card"><BookOpen className="teal" /><h2>Faults are windows, not weather</h2>
          <p>A fault applies to a range of requests at a set rate, drawn from a seed. Outside the window the dependency is healthy, which is what makes recovery testable.</p></article>
        <article className="card"><ShieldCheck className="teal" /><h2>Refusals never reach the dependency</h2>
          <p>A breaker or bulkhead refusal ends the attempt on the spot. It costs nothing downstream, and it is labelled so nobody mistakes it for a dependency failure.</p></article>
        <article className="card"><Timer className="teal" /><h2>Deadlines bound everything</h2>
          <p>The per-attempt timeout caps one call. The request deadline and the attempt budget cap the whole run, and remaining work is cancelled with a visible reason.</p></article>
        <article className="card"><GitBranch className="teal" /><h2>Unknown outcomes stop the loop</h2>
          <p>A lost reply after a possible commit is never retried unless the dependency honours the idempotency key. Otherwise it is an unknown outcome, reported as such.</p></article>
        <article className="card"><CheckCircle2 className="teal" /><h2>Evidence has limits</h2>
          <p>Time is virtual, the dependency is a fixture, and the numbers document the protection logic. They are not production latency or capacity claims.</p></article>
      </div></>}
    {page === "Term Glossary" && <div className="glossary-grid">{glossary.map(([term, definition], index) =>
      <article className="card" key={term}><span className="term-number">{String(index + 1).padStart(2, "0")}</span>
        <h2>{term}</h2><p>{definition}</p></article>)}</div>}
    {page === "Tools & Frameworks" && <div className="tools-grid">{tools.map(([name, description, tag]) =>
      <article className="card tool-card" key={name}><span className="tag">{tag}</span><Layers size={24} className="teal" />
        <h2>{name}</h2><p>{description}</p></article>)}</div>}
    {page === "Code Explained" && <>
      <div className="card code-intro"><Code2 className="teal" /><div><h2>Read the code that is actually running</h2>
        <p>These are allowlisted backend modules, read from the API. Configuration, keys and environment files are never exposed.</p></div></div>
      <div className="tabs module-tabs">{sourceModules.map((name) =>
        <button key={name} className={module === name ? "selected" : ""} onClick={() => setModule(name)}>{name}</button>)}</div>
      <div className="code-caption">{moduleCaptions[module]}</div>
      <pre className="source-code"><code>{source || "Connect to the API to load source."}</code></pre>
    </>}
  </section>;
}
