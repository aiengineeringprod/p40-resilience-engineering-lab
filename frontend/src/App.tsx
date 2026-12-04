import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import {
  Activity, BookOpen, Braces, ChevronRight, CircleHelp, Code2, ExternalLink, Gauge, Info, Layers, LogOut, ShieldCheck, X, Zap,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import Knowledge from "./Knowledge";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import { QrCode } from "lucide-react";
import LabView from "./LabView";
import { buildRunRequest, DEFAULT_FORM, outcomeLabel, percent } from "./logic";
import type { ApiOperation, Catalog, LabForm, LabRun, LabRunSummary, Session, TaxonomyEntry } from "./types";

const knowledgePages = ["About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"];
const workspacePages = ["Fault Lab", "Run History"];

export default function App() {
  const [page, setPage] = useState("Fault Lab");
  const [key, setKey] = useState("");
  const [keyDraft, setKeyDraft] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [taxonomy, setTaxonomy] = useState<TaxonomyEntry[]>([]);
  const [runs, setRuns] = useState<LabRunSummary[]>([]);
  const [activeRun, setActiveRun] = useState<LabRun | null>(null);
  const [form, setForm] = useState<LabForm>(DEFAULT_FORM);
  const [purpose, setPurpose] = useState("Breaker and retry check under a 503 outage window");
  const [correlation, setCorrelation] = useState("outage-drill");
  const [module, setModule] = useState("lab");
  const [source, setSource] = useState("");
  const [operations, setOperations] = useState<ApiOperation[]>([]);
  const [swagger, setSwagger] = useState(false);

  const api = useCallback(async <T,>(path: string, init?: RequestInit): Promise<T> => {
    const response = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", "X-API-Key": key, ...init?.headers },
    });
    const data = await response.json();
    if (!response.ok) throw new Error(`${data.error?.code || response.status}: ${data.error?.message || "Request failed"}`);
    return data;
  }, [key]);

  useEffect(() => {
    if (!session) return;
    let disposed = false;
    void Promise.all([
      api<Catalog>("/api/v1/catalog"), api<TaxonomyEntry[]>("/api/v1/taxonomy"), api<LabRunSummary[]>("/api/v1/fault-runs"),
    ]).then(([catalogData, taxonomyList, history]) => {
      if (disposed) return;
      setCatalog(catalogData); setTaxonomy(taxonomyList); setRuns(history);
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "Loading failed");
    });
    return () => { disposed = true; };
  }, [api, session]);

  useEffect(() => {
    if (page !== "Code Explained" || !session) return;
    let disposed = false;
    setSource("");
    api<{ source: string }>(`/api/v1/code/${module}`).then((result) => {
      if (!disposed) setSource(result.source);
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "Source loading failed");
    });
    return () => { disposed = true; };
  }, [api, module, page, session]);

  useEffect(() => {
    if (page !== "API Explorer") return;
    let disposed = false;
    fetch("/openapi.json").then((response) => response.json()).then((schema: { paths: Record<string, Record<string, { summary?: string }>> }) => {
      if (!disposed) setOperations(Object.entries(schema.paths).flatMap(([path, methods]) =>
        Object.entries(methods).filter(([method]) => ["get", "post"].includes(method))
          .map(([method, operation]) => ({ path, method, summary: operation.summary || path }))));
    }).catch((failure: unknown) => {
      if (!disposed) setError(failure instanceof Error ? failure.message : "OpenAPI loading failed");
    });
    return () => { disposed = true; };
  }, [page]);

  const connect = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await fetch("/api/v1/session", { headers: { "X-API-Key": keyDraft } });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error?.message || "Connection failed");
      setKey(keyDraft); setKeyDraft(""); setSession(result);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Connection failed"); }
    finally { setBusy(false); }
  };

  const canRun = session?.role === "engineer" || session?.role === "operator";

  const startRun = async () => {
    if (!session) return;
    setBusy(true); setError("");
    try {
      const run = await api<LabRun>("/api/v1/fault-runs", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify(buildRunRequest(form, session, correlation, purpose)),
      });
      setActiveRun(run);
      setRuns((previous) => [{
        id: run.id, fault_kind: run.settings.fault.kind, patterns: run.settings.patterns, requests: run.summary.total,
        served_rate: run.summary.served_rate, breaker_opens: run.summary.breaker_opens,
        unknown_outcome: run.summary.unknown_outcome, created_at: run.created_at,
      }, ...previous.filter((item) => item.id !== run.id)]);
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Run failed"); }
    finally { setBusy(false); }
  };

  const openRun = async (id: string) => {
    setError("");
    try { setActiveRun(await api<LabRun>(`/api/v1/fault-runs/${id}`)); setPage("Fault Lab"); }
    catch (failure) { setError(failure instanceof Error ? failure.message : "Could not open run"); }
  };

  const nav = (label: string, Icon: LucideIcon, sub = false) => <button key={label}
    className={`nav-item ${page === label ? "active" : ""} ${sub ? "sub" : ""}`}
    aria-current={page === label ? "page" : undefined} onClick={() => setPage(label)}>
    <Icon size={17} /><span>{label}</span>{page === label && <span className="nav-indicator" />}</button>;

  const completed = runs.filter((item) => item.requests > 0).length;
  const outageRuns = runs.filter((item) => item.breaker_opens > 0).length;

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-icon"><Layers size={23} /></div><div>AGENT<span>ENGINEERING LABS</span></div></div>
      <div className="project-switch"><span className="project-icon">40</span><div>Resilience Engineering Lab<small>Volume 05 / Project 40</small></div><ChevronRight size={15} /></div>
      <nav aria-label="Main navigation">
        <span className="nav-label">WORKSPACE</span>
        {workspacePages.map((label, index) => nav(label, [Zap, QrCode, Activity][index]))}
        <span className="nav-label knowledge-label"><BookOpen size={13} /> KNOWLEDGE BASE</span>
        {knowledgePages.map((label, index) => nav(label, [Info, QrCode, Code2, Layers, BookOpen, Braces][index], true))}
      </nav>
      <div className="sidebar-bottom">
        {nav("Check My Understanding", CircleHelp)}
        <div className="environment"><span className={`connection-dot ${session ? "online" : ""}`} />
          <div>{session ? "Connected workspace" : "Workspace disconnected"}<small>{session ? `${session.tenant_id} / ${session.role}` : "Connect with your API key"}</small></div>
          {session && <button className="icon-button" aria-label="Disconnect" onClick={() => {
            setKey(""); setSession(null); setCatalog(null); setTaxonomy([]); setRuns([]); setActiveRun(null); setSource("");
          }}><LogOut size={15} /></button>}</div>
      </div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><div>Projects <ChevronRight size={13} /> <span>P40</span><ChevronRight size={13} /><strong>{page}</strong></div>
        <span className="top-label"><ShieldCheck size={14} /> Deny by default</span></header>
      <main>
        {error && <div className="error-banner" role="alert">{error}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={16} /></button></div>}
        {!session && <form className="connection-card card" onSubmit={(event) => { void connect(event); }}>
          <div><strong>Connect to your resilience lab</strong><p>Use P40_API_KEY from your local .env. The key stays in memory and is cleared on refresh. A viewer key can read runs but cannot start them.</p></div>
          <label className="sr-only" htmlFor="api-key">API key</label>
          <input id="api-key" type="password" autoComplete="off" placeholder="Enter your API key" value={keyDraft} onChange={(event) => setKeyDraft(event.target.value)} required />
          <button className="primary" disabled={busy}>{busy ? "Connecting..." : "Connect"}</button>
        </form>}

        {page === "Fault Lab" && <>
          <div className="stat-grid">
            {[["FAULT TYPES", catalog ? String(catalog.faults.length).padStart(2, "0") : "--", "Latency, error, timeout, partial", Zap],
              ["PATTERNS", catalog ? String(catalog.patterns.length).padStart(2, "0") : "--", "One module per pattern", ShieldCheck],
              ["RUNS IN HISTORY", String(completed).padStart(2, "0"), "Your tenant, newest first", Activity],
              ["RUNS WITH A BREAKER OPEN", String(outageRuns).padStart(2, "0"), "The protection engaged", Gauge]].map(([label, value, caption, Icon]) => {
                const StatIcon = Icon as LucideIcon;
                return <article className="stat-card" key={String(label)}><span>{String(label)}</span><strong>{String(value)}</strong><small><StatIcon size={12} /> {String(caption)}</small></article>;
              })}
          </div>
          <LabView form={form} setForm={setForm} canRun={!!session && canRun} busy={busy} purpose={purpose} setPurpose={setPurpose}
            correlation={correlation} setCorrelation={setCorrelation} onRun={() => { void startRun(); }} run={activeRun}
            message={session && !canRun ? "Your role can read runs but not start them." : null} />
          {activeRun && activeRun.summary.total > 0 && <p className="muted small">Latest run served {percent(activeRun.summary.served_rate)} strictly and answered {percent(activeRun.summary.answered_rate)} with a usable reply.</p>}
        </>}

        {page === "Run History" && <section className="fade-in">
          <div className="section-heading"><span className="eyebrow">OBSERVE / COMPARE / AUDIT</span><h1>Run History</h1>
            <p>Recent runs in your tenant. Open one to replay its animated attempts in the Fault Lab.</p></div>
          <div className="history-layout">
            <div className="card history-table">{runs.length === 0 ? <div className="empty"><Activity /><h3>No runs yet</h3><p>Start one in Fault Lab.</p></div> :
              <table><thead><tr><th>Run</th><th>Fault</th><th>Patterns</th><th>Served</th><th>Breaker opens</th><th>Unknown</th></tr></thead><tbody>{runs.map((item) => <tr key={item.id}>
                <td><button className="text-button" onClick={() => { void openRun(item.id); }}>{item.id.slice(0, 8)}</button><small>{new Date(item.created_at).toLocaleTimeString()}</small></td>
                <td>{item.fault_kind}</td>
                <td>{item.patterns.length === 0 ? "none" : item.patterns.join(", ")}</td>
                <td>{percent(item.served_rate)}</td>
                <td>{item.breaker_opens}</td>
                <td>{item.unknown_outcome}</td>
              </tr>)}</tbody></table>}</div>
          </div>
        </section>}

        {page === "API Explorer" && <section className="fade-in">
          <div className="page-title"><div><span className="eyebrow">VERSIONED CONTRACTS / OPENAPI 3.1</span><h1>API Explorer</h1><p>Every endpoint below is loaded from the running backend's OpenAPI schema.</p></div>
            <a className="secondary" href="/docs" target="_blank" rel="noreferrer">Open Swagger <ExternalLink size={14} /></a></div>
          <div className="notice">Send X-API-Key on protected routes. POST /api/v1/fault-runs also requires Idempotency-Key. Viewers can read but not start runs. Swagger authorization is separate and is not persisted.</div>
          <div className="api-list">{operations.map((operation) => <article className="card api-row" key={`${operation.method}${operation.path}`}>
            <span className={`http-method ${operation.method}`}>{operation.method.toUpperCase()}</span><div><code>{operation.path}</code><p>{operation.summary}</p></div><Braces size={18} className="muted" />
          </article>)}</div>
          <button className="primary" onClick={() => setSwagger(!swagger)}>{swagger ? "Hide" : "Show"} interactive Swagger</button>
          {swagger && <iframe className="swagger-frame" title="Interactive Swagger API documentation" src="/docs" />}
          <div className="knowledge-grid api-examples">
            <article className="card"><h2>Error taxonomy</h2>
              <table className="taxonomy"><thead><tr><th>Category</th><th>Retry</th><th>Meaning</th></tr></thead><tbody>{taxonomy.map((entry) =>
                <tr key={entry.category}><td><code>{entry.category}</code></td><td>{entry.retryable ? "yes" : "no"}</td><td>{entry.meaning}</td></tr>)}</tbody></table></article>
            <article className="card"><h2>Start a run</h2><pre>{JSON.stringify({
              tenant_id: session?.tenant_id || "learning-lab", caller_id: session?.caller_id || "local-engineer",
              purpose: "Breaker and retry check", correlation_id: "outage-drill", seed: 7, requests: 40,
              patterns: ["timeout", "retry", "breaker", "bulkhead", "fallback"], honour_idempotency_key: true,
              fault: { kind: "error", rate: 1.0, window_start: 5, window_end: 15 },
            }, null, 2)}</pre><p className="muted small">Outcomes you can expect: {["succeeded", "recovered", "degraded", "failed", "unknown_outcome"].map((item) => outcomeLabel(item as LabRun["requests"][number]["outcome"])).join(", ")}.</p></article>
          </div>
        </section>}

        {knowledgePages.filter((label) => label !== "API Explorer" && label !== "From the Book").includes(page) &&
          <Knowledge page={page} module={module} setModule={setModule} source={source} />}
        {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
        <footer><span>P40 / Resilience Engineering Lab</span><span>Learning project. Fixture dependency. Virtual time. No production benchmark claim.</span></footer>
      </main>
    </div>
  </div>;
}
