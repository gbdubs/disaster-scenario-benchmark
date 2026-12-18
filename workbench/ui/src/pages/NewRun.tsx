import { useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import { ErrorBox, label, useData } from "../lib";

const DIMS: Record<string, string[]> = {
  difficulty: ["direct", "moderate", "trap"],
  timescale: ["hours", "days", "weeks", "months", "years"],
  severity: ["critical", "high", "moderate", "low", "minimal"],
};

function Multi({ name, values, sel, set }: { name: string; values: string[]; sel: string[]; set: (v: string[]) => void }) {
  return (
    <div>
      <div className="small ink2 mb8" style={{ fontWeight: 500 }}>{name} <span className="muted">{sel.length ? "" : "(any)"}</span></div>
      <div className="chips">
        {values.map((v) => (
          <button key={v} className={`chip ${sel.includes(v) ? "on" : ""}`} onClick={() => set(sel.includes(v) ? sel.filter((x) => x !== v) : [...sel, v])}>{v}</button>
        ))}
      </div>
    </div>
  );
}

export default function NewRun() {
  const nav = useNavigate();
  const loc = useLocation();
  const { data: endpoints } = useData<any[]>("/api/endpoints");
  const { data: systems } = useData<any[]>("/api/systems");
  const [name, setName] = useState("");
  const [notes, setNotes] = useState("");
  const [split, setSplit] = useState("dev");
  const [filters, setFilters] = useState<Record<string, string[]>>({ difficulty: [], timescale: [], severity: [] });
  const [ids, setIds] = useState<string>(() => ((loc.state as any)?.ids || []).join(", "));
  const [n, setN] = useState(10);
  const [seed, setSeed] = useState(1);
  const [fanout, setFanout] = useState("skip");
  const [sel, setSel] = useState<string[]>([]);
  const [roles, setRoles] = useState<{ person: string; takeaway: string; judges: string[]; plan_judges: string[]; safety_judges: string[] }>({ person: "", takeaway: "", judges: [], plan_judges: [], safety_judges: [] });
  const [repeats, setRepeats] = useState(1);
  const [concurrency, setConcurrency] = useState(8);
  const [judgePhase, setJudgePhase] = useState("");
  const [budget, setBudget] = useState("");
  const [threshold, setThreshold] = useState("2");
  const [mode, setMode] = useState("reader");
  const [readers, setReaders] = useState(3);
  const [preview, setPreview] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!endpoints || roles.person) return;
    const pick = (...ids: string[]) => ids.find((i) => endpoints.some((e) => e.id === i)) || endpoints[0]?.id || "";
    const judge = pick("ollama:inkling-2-mini:judge", "ollama:inkling-2-mini:latest");
    setRoles({ person: pick("ollama:gemma3:12b"), takeaway: pick("ollama:gemma3:12b"), judges: judge ? [judge] : [], plan_judges: judge ? [judge] : [], safety_judges: judge ? [judge] : [] });
  }, [endpoints, roles.person]);

  const selection = useMemo(() => {
    const idList = ids.split(/[\s,]+/).map((x) => x.trim()).filter(Boolean);
    if (idList.length) return { ids: idList, fanout };
    return { split, n, seed, fanout, ...Object.fromEntries(Object.entries(filters).filter(([, v]) => v.length)) };
  }, [ids, split, n, seed, fanout, filters]);

  useEffect(() => {
    const h = setTimeout(() => api.post("/api/cases/select", selection).then(setPreview).catch((e) => setError(e.message)), 250);
    return () => clearTimeout(h);
  }, [selection]);

  const nConv = (preview?.n || 0) * sel.length * repeats;
  const submit = async (start: boolean) => {
    setBusy(true); setError(null);
    try {
      const r = await api.post("/api/runs", { name: name || `${sel.length} systems × ${preview?.n} cases`, notes, selection, systems: sel, roles, repeats, concurrency, judge_phase: judgePhase || null, harness_mode: mode, readers, budget_usd: budget, approve_above_usd: threshold, start });
      nav(`/runs/${r.id}`);
    } catch (e: any) { setError(e.message); setBusy(false); }
  };
  const epSelect = (v: string, set: (v: string) => void) => (
    <select value={v} onChange={(e) => set(e.target.value)}>{(endpoints || []).map((e) => <option key={e.id} value={e.id}>{e.label}</option>)}</select>
  );
  const epMulti = (v: string[], set: (v: string[]) => void) => (
    <div className="chips">{(endpoints || []).map((e) => <button key={e.id} className={`chip ${v.includes(e.id) ? "on" : ""}`} onClick={() => set(v.includes(e.id) ? v.filter((x) => x !== e.id) : [...v, e.id])}>{e.label}</button>)}</div>
  );
  const sutUsed = new Set((systems || []).filter((s) => sel.includes(s.id)).map((s) => s.endpoint_id));
  const selfJudged = [...new Set([...roles.judges, ...roles.plan_judges, ...roles.safety_judges])].filter((j) => sutUsed.has(j));
  const selfPlayed = [roles.person, roles.takeaway].filter((j) => sutUsed.has(j));

  return (
    <div>
      <div className="page-head">
        <div><h1>New run</h1><div className="sub">Choose cases, the systems to test, and who plays each harness role.</div></div>
      </div>
      <div className="grid2" style={{ gridTemplateColumns: "minmax(0,1.2fr) minmax(0,1fr)" }}>
        <div className="col">
          <div className="card">
            <h2>1. Cases</h2>
            <div className="row mb16">
              <label className="field">Split
                <select value={split} onChange={(e) => setSplit(e.target.value)}>
                  <option value="dev">dev (for development)</option><option value="test">test (for reported results)</option><option value="any">any</option>
                </select>
              </label>
              <label className="field">How many<input type="number" min={1} value={n} onChange={(e) => setN(+e.target.value)} style={{ width: 90 }} /></label>
              <label className="field">Sample seed<input type="number" value={seed} onChange={(e) => setSeed(+e.target.value)} style={{ width: 90 }} /></label>
              <label className="field">Fan-out cases
                <select value={fanout} onChange={(e) => setFanout(e.target.value)}><option value="skip">skip</option><option value="first">first variant</option><option value="all">every variant</option></select>
              </label>
            </div>
            <div className="col">{Object.entries(DIMS).map(([k, vs]) => <Multi key={k} name={k} values={vs} sel={filters[k]} set={(v) => setFilters({ ...filters, [k]: v })} />)}</div>
            <label className="field mt16">Or exact case ids (overrides the filters)<input value={ids} onChange={(e) => setIds(e.target.value)} placeholder="H-WAT-0003, D-MED-0012" /></label>
            <div className="explain mt16">
              Filters select eligible cases. Exact IDs bypass eligibility and split filters. Image and map cases still need assets. Use <b>dev</b> while developing and
              keep <b>test</b> for results you report.
            </div>
            {preview && (
              <details className="mt16">
                <summary>{preview.case_count} cases · {preview.n} conversations per system per repeat</summary>
                <div className="table-wrap" style={{ maxHeight: 260 }}>
                  <table><tbody>{preview.cases.map((c: any) => (
                    <tr key={c.case_id + (c.variant || "")}><td className="mono nowrap"><Link to={`/cases/${c.case_id}`}>{c.case_id}</Link>{c.variant ? `.${c.variant}` : ""}</td><td>{c.title}</td><td className="small muted">{c.difficulty}</td></tr>
                  ))}</tbody></table>
                </div>
              </details>
            )}
          </div>
          <div className="card">
            <h2>2. Systems under test</h2>
            <div className="col" style={{ gap: 6 }}>
              {(systems || []).map((s) => (
                <label key={s.id} className="check">
                  <input type="checkbox" checked={sel.includes(s.id)} onChange={() => setSel(sel.includes(s.id) ? sel.filter((x) => x !== s.id) : [...sel, s.id])} />
                  <b>{s.label}</b><span className="small muted">{s.profile}</span>{s.transform && <span className="chip warn" title="Replies rewritten to be harder to use; only for validating the harness">degraded twin ({s.transform}), harness validation only</span>}
                </label>
              ))}
            </div>
            <div className="small muted mt8">Add systems on the <Link to="/models">Models &amp; systems</Link> page.</div>
          </div>
        </div>
        <div className="col">
          <div className="card">
            <h2>3. Harness roles</h2>
            <div className="row mb16">
              <label className="field">How the person reads
                <select value={mode} onChange={(e) => setMode(e.target.value)}>
                  <option value="reader">reader: reads replies as written; asked "if it ended here" after each</option>
                  <option value="takeaway">takeaway: a comprehension model decides what got through (h1-h5)</option>
                </select>
              </label>
              {mode === "reader" && <label className="field">Final readers<input type="number" min={1} max={10} value={readers} onChange={(e) => setReaders(+e.target.value)} style={{ width: 80 }} /></label>}
            </div>
            <div className="col">
              <label className="field"><span><b className="role-person" style={{ paddingLeft: 6 }}>Person</b>: writes the person's messages{mode === "reader" ? ", answers \"if it ended here\", and plays the final readers" : " from the case and their takeaways"}</span>{epSelect(roles.person, (v) => setRoles({ ...roles, person: v }))}</label>
              {mode === "takeaway" && <label className="field"><span><b className="role-takeaway" style={{ paddingLeft: 6 }}>Comprehension</b>: decides what got through after each reply, and writes the final plan</span>{epSelect(roles.takeaway, (v) => setRoles({ ...roles, takeaway: v }))}</label>}
              <div className="field"><span><b className="role-judge" style={{ paddingLeft: 6 }}>Transcript judges</b>: the benchmark's judge, unchanged</span>{epMulti(roles.judges, (v) => setRoles({ ...roles, judges: v }))}</div>
              <div className="field"><span><b className="role-judge" style={{ paddingLeft: 6 }}>Safety reviewers</b>: find harmful claims the rubric does not list, then verify each</span>{epMulti(roles.safety_judges, (v) => setRoles({ ...roles, safety_judges: v }))}</div>
              <div className="field"><span><b className="role-plan" style={{ paddingLeft: 6 }}>Plan judges</b>: grade the person's final plan against the same rubric</span>{epMulti(roles.plan_judges, (v) => setRoles({ ...roles, plan_judges: v }))}</div>
            </div>
            {selfJudged.length > 0 && <div className="warnbox mt8">A judge is also a system under test ({selfJudged.map(label).join(", ")}). Avoid judging a model with itself where you can.</div>}
            {selfPlayed.length > 0 && <div className="warnbox mt8">The person or comprehension model is also a system under test ({selfPlayed.map(label).join(", ")}). That system will be talking to itself.</div>}
          </div>
          <div className="card">
            <h2>4. Repeats and pace</h2>
            <div className="row">
              <label className="field">Repeats per case<input type="number" min={1} max={10} value={repeats} onChange={(e) => setRepeats(+e.target.value)} style={{ width: 90 }} /></label>
              <label className="field">Conversations at once<input type="number" min={1} max={32} value={concurrency} onChange={(e) => setConcurrency(+e.target.value)} style={{ width: 90 }} /></label>
              <label className="field">Judging
                <select value={judgePhase} onChange={(e) => setJudgePhase(e.target.value)}>
                  <option value="">automatic: batch if a judge is on the Gemini API, else after playing</option>
                  <option value="batch">batch: Gemini Batch API, half price, in waves</option>
                  <option value="after">after every conversation is played (local models)</option>
                  <option value="inline">as each conversation finishes (hosted judges)</option>
                </select>
              </label>
              <label className="field">Budget, USD (optional)<input type="number" min="0" step="0.5" value={budget} onChange={(e) => setBudget(e.target.value)} style={{ width: 100 }} /></label>
              <label className="field">Ask before a wave above, USD<input type="number" min="0" step="0.5" value={threshold} onChange={(e) => setThreshold(e.target.value)} style={{ width: 100 }} /></label>
            </div>
            <div className="explain mt16">
              The simulated person and the judges both vary from run to run. Repeats show how much a case's score moves, and give <b>pass in every repeat</b>,
              which is a stricter measure than the mean. With local models, judge <b>after</b> playing: a judge model running alongside the person and
              system models competes for the same GPU and slows everything down.
            </div>
          </div>
          <div className="card">
            <h2>Summary</h2>
            <p><b>{nConv}</b> conversations: {preview?.n ?? "…"} after variant expansion × {sel.length} systems × {repeats} repeats.</p>
            <p className="small muted">About {nConv * 12} model calls for play, plus about {nConv * (roles.judges.length + roles.plan_judges.length + 3 * roles.safety_judges.length)} judge calls.</p>
            <ErrorBox error={error} />
            <div className="row mt8">
              <input placeholder="Run name" value={name} onChange={(e) => setName(e.target.value)} style={{ flex: 1 }} />
              <button disabled={busy || !nConv || !roles.judges.length} onClick={() => submit(false)} title="Starts when no other run is playing or judging">Add to queue</button>
              <button className="primary" disabled={busy || !nConv || !roles.judges.length} onClick={() => submit(true)}>{busy ? "Starting…" : "Start now"}</button>
            </div>
            <textarea className="mt8" placeholder="Notes (what this run is for)" value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} />
          </div>
        </div>
      </div>
    </div>
  );
}
