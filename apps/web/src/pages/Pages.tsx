import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { apiRequest } from "../lib/api";
import { useAuth } from "../lib/auth";

export const Badge: React.FC<{ value: string }> = ({ value }) => {
  const styles: Record<string, string> = {
    OVERTURNS: "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300",
    INVALIDATED: "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300",
    NARROWS: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300",
    POTENTIALLY_STALE: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300",
    EXTENDS: "bg-blue-100 text-blue-700 dark:bg-blue-950 dark:text-blue-300",
    UNCERTAIN: "bg-violet-100 text-violet-700 dark:bg-violet-950 dark:text-violet-300",
    UNDER_REVIEW: "bg-violet-100 text-violet-700 dark:bg-violet-950 dark:text-violet-300",
    ACTIVE: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300",
    indexed: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300",
    SYNTHETIC: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300",
    supported: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300",
    unsupported: "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300",
  };
  return (
    <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${styles[value] || "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"}`}>
      {value}
    </span>
  );
};

// 1 & 2. Login / Registration
export const AuthPage: React.FC<{ mode: "login" | "register" }> = ({ mode }) => {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (mode === "login") await login(email, password);
      else await register(email, fullName, password);
      navigate("/");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4 dark:bg-slate-950">
      <div className="card w-full max-w-md space-y-4">
        <div>
          <h1 className="text-2xl font-bold">Overturn</h1>
          <p className="text-sm text-slate-500">Know which past answers a new document just broke.</p>
        </div>
        <form onSubmit={onSubmit} className="space-y-3" aria-label={mode === "login" ? "Sign in form" : "Registration form"}>
          {mode === "register" && (
            <div>
              <label htmlFor="full-name" className="mb-1 block text-xs font-semibold text-slate-500">Full Name</label>
              <input id="full-name" className="input" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
            </div>
          )}
          <div>
            <label htmlFor="email" className="mb-1 block text-xs font-semibold text-slate-500">Email</label>
            <input id="email" className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </div>
          <div>
            <label htmlFor="password" className="mb-1 block text-xs font-semibold text-slate-500">Password</label>
            <input id="password" className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </div>
          {error && <p role="alert" className="text-xs text-red-600">{error}</p>}
          <button type="submit" disabled={busy} className="btn-primary w-full">
            {busy ? "Please wait..." : mode === "login" ? "Sign In" : "Create Account"}
          </button>
        </form>
        <p className="text-xs text-slate-500">
          {mode === "login" ? (
            <>No account? <Link to="/register" className="text-blue-600 underline">Register</Link></>
          ) : (
            <>Already have an account? <Link to="/login" className="text-blue-600 underline">Sign In</Link></>
          )}
        </p>
      </div>
    </div>
  );
};

// 3. Workspaces
export const WorkspacesPage: React.FC = () => {
  const { token, workspaces, workspaceId, setWorkspaceId, refreshWorkspaces } = useAuth();
  const [name, setName] = useState("");
  const createMut = useMutation({
    mutationFn: () => apiRequest("/workspaces", { method: "POST", body: JSON.stringify({ name }) }, token),
    onSuccess: async () => { setName(""); await refreshWorkspaces(); },
  });
  return (
    <div className="space-y-4">
      <h2 className="text-xl font-bold">Workspaces</h2>
      <div className="card flex gap-2">
        <input className="input" placeholder="New workspace name" aria-label="New workspace name" value={name} onChange={(e) => setName(e.target.value)} />
        <button className="btn-primary whitespace-nowrap" onClick={() => createMut.mutate()} disabled={!name.trim() || createMut.isPending}>Create</button>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {workspaces.map((w) => (
          <div key={w.id} className={`card ${w.id === workspaceId ? "ring-2 ring-blue-500" : ""}`}>
            <div className="flex items-center justify-between"><h3 className="font-semibold">{w.name}</h3><Badge value={w.role} /></div>
            <p className="mt-2 text-xs text-slate-500">{w.stats.documents} docs · {w.stats.answers} answers · {w.stats.unread_alerts} unread alerts</p>
            <button className="btn-secondary mt-3" onClick={() => setWorkspaceId(w.id)}>Select Workspace</button>
          </div>
        ))}
      </div>
    </div>
  );
};

// 4. Overview Dashboard
export const OverviewPage: React.FC = () => {
  const { token, workspaceId } = useAuth();
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ["overview", workspaceId],
    queryFn: () => apiRequest<Record<string, any>>(`/workspaces/${workspaceId}/overview`, {}, token),
    enabled: Boolean(workspaceId),
  });
  const seedMut = useMutation({
    mutationFn: () => apiRequest(`/workspaces/${workspaceId}/demo/seed`, { method: "POST" }, token),
    onSuccess: () => qc.invalidateQueries(),
  });
  const m = data?.metrics || {};
  return (
    <div className="space-y-5">
      <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
        <strong>Active Mode:</strong> {data?.operating_mode || "loading"} ({data?.is_real_ai ? "Real Local LLM" : "CPU Deterministic Adapters — NOT neural LLM inference"}).
      </div>
      {error && <div role="alert" className="card text-red-600">{(error as Error).message}</div>}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold">Overview Dashboard</h2>
        <div className="flex gap-2">
          <button className="btn-primary" onClick={() => seedMut.mutate()} disabled={seedMut.isPending}>
            {seedMut.isPending ? "Loading demo..." : "Load Synthetic Demo"}
          </button>
          <Link className="btn-secondary" to="/ask">Ask AI</Link>
        </div>
      </div>
      {isLoading ? <div className="card text-sm text-slate-500">Loading workspace metrics...</div> : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[["Documents", m.documents], ["Watched Answers", m.watched_answers], ["Claims", m.claims], ["Defeaters", m.defeaters], ["Unread Alerts", m.alerts_unread], ["Total Alerts", m.alerts_total]].map(([lbl, val]) => (
            <div key={String(lbl)} className="card">
              <div className="text-xs text-slate-500">{lbl}</div>
              <div className="mt-1 text-3xl font-bold">{val ?? 0}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

// 5-8. Knowledge Base, Details, Upload
export const DocumentsPage: React.FC = () => {
  const { token, workspaceId } = useAuth();
  const [search, setSearch] = useState("");
  const { data, isLoading } = useQuery({
    queryKey: ["docs", workspaceId, search],
    queryFn: () => apiRequest<{ items: Array<Record<string, any>>; total: number }>(`/workspaces/${workspaceId}/documents${search ? `?search=${encodeURIComponent(search)}` : ""}`, {}, token),
    enabled: Boolean(workspaceId),
  });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-bold">Knowledge Base ({data?.total ?? 0})</h2>
        <Link to="/documents/upload" className="btn-primary">Upload Document</Link>
      </div>
      <input className="input max-w-sm" placeholder="Search documents..." aria-label="Search documents" value={search} onChange={(e) => setSearch(e.target.value)} />
      <div className="card overflow-x-auto">
        {isLoading ? <p className="text-sm text-slate-500">Loading documents...</p> : (
          <table className="w-full text-left text-sm">
            <thead><tr className="border-b text-xs uppercase text-slate-500"><th className="py-2">Title</th><th>Type</th><th>Version</th><th>Authority</th><th>Access</th><th>Status</th><th></th></tr></thead>
            <tbody>
              {(data?.items || []).map((d) => (
                <tr key={d.id} className="border-b last:border-0">
                  <td className="py-2 font-medium">{d.title} {d.is_synthetic && <Badge value="SYNTHETIC" />}</td>
                  <td>{d.source_type}</td>
                  <td>v{d.current_version}</td>
                  <td>{Number(d.source_authority).toFixed(2)}</td>
                  <td><Badge value={d.access_level} /></td>
                  <td><Badge value={d.status} /></td>
                  <td><Link className="text-blue-600 underline" to={`/documents/${d.id}`}>Details</Link></td>
                </tr>
              ))}
              {!(data?.items || []).length && <tr><td colSpan={7} className="py-4 text-center text-slate-500">No documents found.</td></tr>}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
};

export const DocumentDetailPage: React.FC = () => {
  const { id } = useParams();
  const { token, workspaceId } = useAuth();
  const { data, isLoading, error } = useQuery({
    queryKey: ["doc", workspaceId, id],
    queryFn: () => apiRequest<Record<string, any>>(`/workspaces/${workspaceId}/documents/${id}`, {}, token),
    enabled: Boolean(workspaceId && id),
  });
  if (isLoading) return <div className="card">Loading document...</div>;
  if (error) return <div role="alert" className="card text-red-600">{(error as Error).message}</div>;
  if (!data) return null;
  return (
    <div className="space-y-4">
      <h2 className="text-xl font-bold">{data.document.title}</h2>
      <div className="card"><h3 className="mb-2 font-semibold">Extracted Text Preview</h3><pre className="whitespace-pre-wrap text-xs">{data.preview_text}</pre></div>
      <div className="card"><h3 className="mb-2 font-semibold">Version History ({data.versions.length})</h3>
        {data.versions.map((v: any) => <div key={v.id} className="border-b py-2 text-sm last:border-0"><strong>v{v.version_number}</strong> · {v.chunk_count} chunks · {v.change_summary}</div>)}
      </div>
    </div>
  );
};

export const DocumentUploadPage: React.FC = () => {
  const { token, workspaceId } = useAuth();
  const navigate = useNavigate();
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [authority, setAuthority] = useState("0.85");
  const [accessLevel, setAccessLevel] = useState("workspace");
  const mut = useMutation({
    mutationFn: () =>
      apiRequest(`/workspaces/${workspaceId}/documents/upload-text`, {
        method: "POST",
        body: JSON.stringify({ title, filename: "update.txt", content, source_authority: Number(authority), access_level: accessLevel, run_monitoring: true }),
      }, token),
    onSuccess: () => navigate("/alerts"),
  });
  return (
    <div className="card max-w-2xl space-y-3">
      <h2 className="text-xl font-bold">Upload Document & Trigger Monitoring</h2>
      <input className="input" placeholder="Document title" value={title} onChange={(e) => setTitle(e.target.value)} />
      <div className="grid grid-cols-2 gap-3">
        <input className="input" type="number" step="0.05" min="0" max="1" aria-label="Source authority" value={authority} onChange={(e) => setAuthority(e.target.value)} />
        <select className="input" aria-label="Access level" value={accessLevel} onChange={(e) => setAccessLevel(e.target.value)}>
          <option value="workspace">workspace</option><option value="public">public</option><option value="restricted">restricted</option><option value="confidential">confidential</option>
        </select>
      </div>
      <textarea className="input" rows={7} placeholder="Paste policy or circular text..." value={content} onChange={(e) => setContent(e.target.value)} />
      {mut.error && <p role="alert" className="text-xs text-red-600">{(mut.error as Error).message}</p>}
      <button className="btn-primary" onClick={() => mut.mutate()} disabled={!title || !content || mut.isPending}>
        {mut.isPending ? "Ingesting..." : "Ingest & Run Defeater Monitoring"}
      </button>
    </div>
  );
};

// 9. Ask AI
export const AskPage: React.FC = () => {
  const { token, workspaceId } = useAuth();
  const [question, setQuestion] = useState("");
  const mut = useMutation({
    mutationFn: () => apiRequest<Record<string, any>>(`/workspaces/${workspaceId}/ask`, { method: "POST", body: JSON.stringify({ question, watch_answer: true }) }, token),
  });
  const ans = mut.data?.answer;
  return (
    <div className="space-y-4">
      <h2 className="text-xl font-bold">Ask AI (Hybrid RAG)</h2>
      <div className="card flex gap-2">
        <input className="input" placeholder="Ask a question about your documents..." aria-label="Question" value={question} onChange={(e) => setQuestion(e.target.value)} />
        <button className="btn-primary" onClick={() => mut.mutate()} disabled={!question.trim() || mut.isPending}>{mut.isPending ? "Thinking..." : "Ask"}</button>
      </div>
      {ans && (
        <div className="card space-y-3">
          <div className="flex justify-between"><span className="font-semibold">Answer</span><Badge value={ans.operating_mode} /></div>
          <p>{ans.text}</p>
          <p className="text-xs text-slate-500">Extracted {ans.claims_extracted} claims · Compiled {ans.defeaters_compiled} defeaters</p>
          <div className="space-y-2 border-t pt-3">
            <h4 className="text-xs font-semibold uppercase text-slate-500">Citations ({(ans.citations || []).length})</h4>
            {(ans.citations || []).map((c: any) => (
              <div key={c.index} className="rounded bg-slate-50 p-2 text-xs dark:bg-slate-800">
                <strong>[{c.index}] {c.document_title} (v{c.document_version})</strong>
                <p className="text-slate-600 dark:text-slate-300">{c.quote}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

// 11. Watched Answers
export const AnswersPage: React.FC = () => {
  const { token, workspaceId } = useAuth();
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["answers", workspaceId],
    queryFn: () => apiRequest<{ items: Array<Record<string, any>> }>(`/workspaces/${workspaceId}/answers`, {}, token),
    enabled: Boolean(workspaceId),
  });
  const toggleMut = useMutation({
    mutationFn: (id: string) => apiRequest(`/workspaces/${workspaceId}/answers/${id}/toggle-watch`, { method: "POST" }, token),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["answers", workspaceId] }),
  });
  return (
    <div className="space-y-4">
      <h2 className="text-xl font-bold">Watched Historical Answers</h2>
      {isLoading ? <div className="card">Loading answers...</div> : (
        <div className="space-y-3">
          {(data?.items || []).map((a) => (
            <div key={a.id} className="card space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <strong className="text-sm">{a.question}</strong>
                <div className="flex items-center gap-2">
                  <Badge value={a.lifecycle_state} />
                  <button className="btn-secondary text-xs" onClick={() => toggleMut.mutate(a.id)}>
                    {a.is_watched ? "Watching" : "Paused"}
                  </button>
                </div>
              </div>
              <p className="text-sm text-slate-700 dark:text-slate-300">{a.text}</p>
              <div className="text-xs text-slate-500">v{a.current_version} · {a.claim_count} claims · {a.defeater_count} defeaters · {a.alert_count} alerts · mode: {a.operating_mode}</div>
            </div>
          ))}
          {!(data?.items || []).length && <div className="card text-sm text-slate-500">No answers yet.</div>}
        </div>
      )}
    </div>
  );
};

// 13. Claim Explorer
export const ClaimsPage: React.FC = () => {
  const { token, workspaceId } = useAuth();
  const [stateFilter, setStateFilter] = useState("");
  const { data } = useQuery({
    queryKey: ["claims", workspaceId, stateFilter],
    queryFn: () => apiRequest<{ items: Array<Record<string, any>> }>(`/workspaces/${workspaceId}/claims${stateFilter ? `?state=${stateFilter}` : ""}`, {}, token),
    enabled: Boolean(workspaceId),
  });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-bold">Claim Explorer ({(data?.items || []).length})</h2>
        <select className="input w-auto" aria-label="Filter claim state" value={stateFilter} onChange={(e) => setStateFilter(e.target.value)}>
          <option value="">All states</option><option value="ACTIVE">ACTIVE</option><option value="UNDER_REVIEW">UNDER_REVIEW</option><option value="POTENTIALLY_STALE">POTENTIALLY_STALE</option><option value="INVALIDATED">INVALIDATED</option>
        </select>
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead><tr className="border-b text-xs uppercase text-slate-500"><th className="py-2">Claim</th><th>Entity</th><th>Attribute</th><th>Value</th><th>State</th></tr></thead>
          <tbody>
            {(data?.items || []).map((c) => (
              <tr key={c.id} className="border-b last:border-0">
                <td className="py-2">{c.text}</td><td><code>{c.entity || "-"}</code></td><td><code>{c.attribute || "-"}</code></td><td>{c.value || "-"}</td><td><Badge value={c.state} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

// 14. Defeater Explorer
export const DefeatersPage: React.FC = () => {
  const { token, workspaceId } = useAuth();
  const [typeFilter, setTypeFilter] = useState("");
  const { data: stats } = useQuery({
    queryKey: ["def-stats", workspaceId],
    queryFn: () => apiRequest<Record<string, any>>(`/workspaces/${workspaceId}/defeaters/stats`, {}, token),
    enabled: Boolean(workspaceId),
  });
  const { data } = useQuery({
    queryKey: ["defeaters", workspaceId, typeFilter],
    queryFn: () => apiRequest<{ items: Array<Record<string, any>> }>(`/workspaces/${workspaceId}/defeaters${typeFilter ? `?defeater_type=${typeFilter}` : ""}`, {}, token),
    enabled: Boolean(workspaceId),
  });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-bold">Defeater Index Explorer ({stats?.total_defeaters ?? 0})</h2>
        <select className="input w-auto" aria-label="Filter defeater type" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
          <option value="">All types</option><option value="NEW_VALUE">NEW_VALUE</option><option value="EXCEPTION">EXCEPTION</option><option value="SCOPE_CHANGE">SCOPE_CHANGE</option><option value="NEW_LIST_MEMBER">NEW_LIST_MEMBER</option><option value="COUNTEREXAMPLE">COUNTEREXAMPLE</option>
        </select>
      </div>
      <div className="rounded-lg bg-blue-50 p-3 text-xs text-blue-900 dark:bg-blue-950/40 dark:text-blue-200">
        Generated defeaters are <strong>hypothetical defeat conditions</strong>, stored separately from verified knowledge base facts.
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead><tr className="border-b text-xs uppercase text-slate-500"><th className="py-2">Type</th><th>Condition</th><th>Keywords</th><th>Priority</th></tr></thead>
          <tbody>
            {(data?.items || []).slice(0, 100).map((d) => (
              <tr key={d.id} className="border-b last:border-0">
                <td className="py-2"><Badge value={d.defeater_type} /></td>
                <td className="py-2">{d.condition_text}</td>
                <td className="text-xs text-slate-500">{(d.keywords || []).slice(0, 6).join(", ")}</td>
                <td>{Number(d.priority).toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

// 15 & 16 & 17. Alert Inbox + Evidence Comparison + Verdict Feedback
export const AlertsPage: React.FC = () => {
  const { token, workspaceId } = useAuth();
  const qc = useQueryClient();
  const [verdictFilter, setVerdictFilter] = useState("");
  const { data, isLoading } = useQuery({
    queryKey: ["alerts", workspaceId, verdictFilter],
    queryFn: () => apiRequest<{ items: Array<Record<string, any>>; unread_count: number }>(`/workspaces/${workspaceId}/alerts${verdictFilter ? `?verdict=${verdictFilter}` : ""}`, {}, token),
    enabled: Boolean(workspaceId),
  });
  const actMut = useMutation({
    mutationFn: ({ id, path, body }: { id: string; path: string; body?: object }) =>
      apiRequest(`/workspaces/${workspaceId}/alerts/${id}/${path}`, { method: "POST", body: body ? JSON.stringify(body) : undefined }, token),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["alerts", workspaceId] }),
  });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-bold">Alert Inbox ({data?.unread_count ?? 0} unread)</h2>
        <select className="input w-auto" aria-label="Filter verdict" value={verdictFilter} onChange={(e) => setVerdictFilter(e.target.value)}>
          <option value="">All verdicts</option><option value="OVERTURNS">OVERTURNS</option><option value="NARROWS">NARROWS</option><option value="EXTENDS">EXTENDS</option><option value="UNCERTAIN">UNCERTAIN</option>
        </select>
      </div>
      {isLoading ? <div className="card">Loading alerts...</div> : (
        <div className="space-y-3">
          {(data?.items || []).map((a) => (
            <div key={a.id} className="card space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2"><Badge value={a.verdict} /><strong className="text-sm">{a.title}</strong></div>
                <span className="text-xs text-slate-500">{Math.round(a.confidence * 100)}% conf · {a.status}</span>
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-300">{a.explanation}</p>
              <div className="grid gap-3 md:grid-cols-2">
                <div className="rounded-lg bg-slate-100 p-3 text-xs dark:bg-slate-800"><strong className="block text-slate-500">OLD CLAIM</strong>{a.old_claim_text}</div>
                <div className="rounded-lg bg-amber-50 p-3 text-xs dark:bg-amber-950/40"><strong className="block text-amber-700">NEW EVIDENCE ({a.document_title})</strong>{a.new_evidence_text}</div>
              </div>
              <div className="flex flex-wrap gap-2">
                <button className="btn-secondary text-xs" onClick={() => actMut.mutate({ id: a.id, path: "acknowledge" })}>Acknowledge</button>
                <button className="btn-secondary text-xs" onClick={() => actMut.mutate({ id: a.id, path: "dismiss" })}>Dismiss</button>
                <button className="btn-primary text-xs" onClick={() => actMut.mutate({ id: a.id, path: "verdict", body: { verdict: a.verdict, is_false_positive: false } })}>Confirm</button>
                <button className="btn-secondary text-xs" onClick={() => actMut.mutate({ id: a.id, path: "verdict", body: { verdict: "UNRELATED", is_false_positive: true } })}>False Positive</button>
              </div>
            </div>
          ))}
          {!(data?.items || []).length && <div className="card text-sm text-slate-500">No alerts yet.</div>}
        </div>
      )}
    </div>
  );
};

// 18. Dependency Graph
export const GraphPage: React.FC = () => {
  const { token, workspaceId } = useAuth();
  const { data } = useQuery({
    queryKey: ["graph", workspaceId],
    queryFn: () => apiRequest<{ nodes: Array<any>; edges: Array<any>; node_count: number; edge_count: number }>(`/workspaces/${workspaceId}/claims/graph`, {}, token),
    enabled: Boolean(workspaceId),
  });
  return (
    <div className="space-y-4">
      <h2 className="text-xl font-bold">Claim Dependency Graph ({data?.node_count ?? 0} nodes, {data?.edge_count ?? 0} edges)</h2>
      <div className="card flex flex-wrap gap-2">
        {(data?.nodes || []).map((n) => (
          <div key={n.id} className="rounded-lg border border-slate-200 bg-slate-50 p-2 text-xs dark:border-slate-700 dark:bg-slate-800">
            <Badge value={n.state} /> <span className="ml-1">{n.label}</span>
          </div>
        ))}
        {!(data?.nodes || []).length && <p className="text-sm text-slate-500">No claims in graph yet.</p>}
      </div>
    </div>
  );
};

// 20 & 21. Research Benchmarks & Experiments
export const ResearchPage: React.FC = () => {
  const { token } = useAuth();
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ["experiments"],
    queryFn: () => apiRequest<{ items: Array<Record<string, any>> }>("/research/experiments", {}, token),
  });
  const runMut = useMutation({
    mutationFn: (smoke: boolean) =>
      apiRequest("/research/experiments/run", {
        method: "POST",
        body: JSON.stringify({ dataset_name: smoke ? "overturn_smoke_v1" : "overturn_indirect_v1", split: "test", candidate_budget: 10, seed: 42, smoke }),
      }, token),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["experiments"] }),
  });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-bold">Research Benchmarks & Experiments</h2>
        <button className="btn-primary" onClick={() => runMut.mutate(true)} disabled={runMut.isPending}>
          {runMut.isPending ? "Running..." : "Run Smoke Benchmark (8 Baselines)"}
        </button>
      </div>
      {(data?.items || []).map((exp) => (
        <div key={exp.id} className="card space-y-2 overflow-x-auto">
          <div className="flex justify-between"><strong>{exp.name}</strong><Badge value={exp.hypothesis_status} /></div>
          <table className="w-full text-left text-xs">
            <thead><tr className="border-b uppercase text-slate-500"><th className="py-1">Method</th><th>Prec</th><th>Rec</th><th>F1</th><th>IndRec</th><th>Calls</th><th>Ratio</th></tr></thead>
            <tbody>
              {(exp.results || []).map((r: any) => (
                <tr key={r.method_name} className="border-b last:border-0">
                  <td className="py-1 font-medium">{r.method_name}</td>
                  <td>{(r.precision * 100).toFixed(1)}%</td><td>{(r.recall * 100).toFixed(1)}%</td>
                  <td>{(r.f1 * 100).toFixed(1)}%</td><td>{(r.indirect_recall * 100).toFixed(1)}%</td>
                  <td>{r.verifier_calls}</td><td>{(r.verifier_call_ratio * 100).toFixed(2)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </div>
  );
};

// 22. Developer Integrations
export const IntegrationsPage: React.FC = () => {
  const { token, workspaceId } = useAuth();
  const qc = useQueryClient();
  const [createdKey, setCreatedKey] = useState("");
  const { data } = useQuery({
    queryKey: ["api-keys", workspaceId],
    queryFn: () => apiRequest<{ items: Array<any> }>(`/workspaces/${workspaceId}/api-keys`, {}, token),
    enabled: Boolean(workspaceId),
  });
  const createMut = useMutation({
    mutationFn: () => apiRequest<{ api_key: string }>(`/workspaces/${workspaceId}/api-keys`, { method: "POST", body: JSON.stringify({ name: "External RAG Client" }) }, token),
    onSuccess: (res) => { setCreatedKey(res.api_key); qc.invalidateQueries({ queryKey: ["api-keys", workspaceId] }); },
  });
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between"><h2 className="text-xl font-bold">Developer Integrations</h2><button className="btn-primary" onClick={() => createMut.mutate()}>Create API Key</button></div>
      {createdKey && <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs"><strong>Copy once:</strong> <code>{createdKey}</code></div>}
      <div className="card">
        {(data?.items || []).map((k) => <div key={k.id} className="flex justify-between border-b py-2 text-sm last:border-0"><span>{k.name}</span><code>{k.key_prefix}...</code></div>)}
        {!(data?.items || []).length && <p className="text-sm text-slate-500">No API keys created yet.</p>}
      </div>
    </div>
  );
};

// 27. System Capabilities & Settings
export const CapabilitiesPage: React.FC = () => {
  const { token } = useAuth();
  const { data } = useQuery({
    queryKey: ["capabilities"],
    queryFn: () => apiRequest<Record<string, any>>("/system/capabilities", {}, token),
  });
  return (
    <div className="space-y-4">
      <h2 className="text-xl font-bold">System Settings & Hardware Capabilities</h2>
      {data && (
        <div className="card space-y-2 text-sm">
          <div><strong>Recommended Tier:</strong> <code>{data.recommended_tier}</code></div>
          <div><strong>Recommended Mode:</strong> <code>{data.recommended_mode}</code></div>
          <div><strong>RAM:</strong> {data.ram_free_gb} GB free / {data.ram_total_gb} GB total ({data.ram_load_pct}% load)</div>
          <div><strong>GPU Detected:</strong> {String(data.gpu_detected)} · <strong>Ollama Reachable:</strong> {String(data.ollama_reachable)}</div>
          <p className="text-xs text-slate-500">{data.notes}</p>
        </div>
      )}
    </div>
  );
};

// Generic live JSON inspector for admin/audit/user views
export const GenericListPage: React.FC<{ title: string; endpoint: string; note?: string; scoped?: boolean }> = ({ title, endpoint, note, scoped = true }) => {
  const { token, workspaceId } = useAuth();
  const path = scoped ? `/workspaces/${workspaceId}${endpoint}` : endpoint;
  const { data, isLoading, error } = useQuery({
    queryKey: [path],
    queryFn: () => apiRequest<Record<string, any>>(path, {}, token),
    enabled: !scoped || Boolean(workspaceId),
  });
  return (
    <div className="space-y-4">
      <h2 className="text-xl font-bold">{title}</h2>
      {note && <div className="rounded-lg bg-blue-50 p-3 text-xs text-blue-900 dark:bg-blue-950/40 dark:text-blue-200">{note}</div>}
      {isLoading && <div className="card">Loading...</div>}
      {error && <div role="alert" className="card text-red-600">{(error as Error).message}</div>}
      {data && <div className="card overflow-x-auto"><pre className="text-xs">{JSON.stringify(data, null, 2)}</pre></div>}
    </div>
  );
};

export const HelpPage: React.FC = () => (
  <div className="card space-y-2">
    <h2 className="text-xl font-bold">Help & Documentation</h2>
    <p className="text-sm text-slate-600 dark:text-slate-300">
      Overturn compiles typed defeat conditions (<code>NEW_VALUE</code>, <code>EXCEPTION</code>, <code>SCOPE_CHANGE</code>, <code>NEW_LIST_MEMBER</code>, <code>COUNTEREXAMPLE</code>) for watched historical RAG answers and monitors incoming documents via reverse retrieval.
    </p>
  </div>
);
