import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Chip, fmt, useData } from "../lib";

const FACETS: [string, string[]][] = [
  ["difficulty", ["direct", "moderate", "trap"]],
  ["timescale", ["hours", "days", "weeks", "months", "years"]],
  ["severity", ["critical", "high", "moderate", "low", "minimal"]],
  ["split", ["dev", "test"]],
];

export default function Cases() {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const [f, setF] = useState<Record<string, string[]>>({});
  const [elig, setElig] = useState("runnable");
  const [played, setPlayed] = useState("");
  const [page, setPage] = useState(0);
  const params = new URLSearchParams({ q, eligible: elig, played, limit: "100", offset: String(page * 100), ...Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v.join(",")])) });
  const { data } = useData<any>(`/api/cases?${params}`);
  const toggle = (k: string, v: string) => { const cur = f[k] || []; setF({ ...f, [k]: cur.includes(v) ? cur.filter((x) => x !== v) : [...cur, v] }); setPage(0); };
  return (
    <div>
      <div className="page-head">
        <div><h1>Cases</h1><div className="sub">The 5,000 benchmark cases, from the pulled <span className="mono">cases</span> data segment. Each one is a person with a functional need; open a case to see what the person knows, what they reveal only if asked, and the rubric.</div></div>
      </div>
      <div className="card mb16">
        <div className="row">
          <input placeholder="Search id, title or topic" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} style={{ width: 300 }} />
          <select value={elig} onChange={(e) => { setElig(e.target.value); setPage(0); }}><option value="runnable">eligible and runnable</option><option value="yes">eligible</option><option value="">all</option></select>
          <select value={played} onChange={(e) => { setPlayed(e.target.value); setPage(0); }}><option value="">played or not</option><option value="yes">played in the workbench</option></select>
          <span className="spacer" /><span className="small muted">{data ? `${fmt.n(data.total, 0)} cases` : ""}</span>
        </div>
        <div className="row mt16" style={{ gap: 24, alignItems: "flex-start" }}>
          {FACETS.map(([k, vs]) => (
            <div key={k}>
              <div className="tiny muted mb8" style={{ textTransform: "uppercase", letterSpacing: "0.04em" }}>{k}</div>
              <div className="chips">{vs.map((v) => <button key={v} className={`chip ${(f[k] || []).includes(v) ? "on" : ""}`} onClick={() => toggle(k, v)}>{v} <span className="muted">{data?.facets[k]?.[v] ?? 0}</span></button>)}</div>
            </div>
          ))}
        </div>
      </div>
      <div className="card flush">
        <table>
          <thead><tr><th>Case</th><th>Title</th><th>Difficulty</th><th>Severity</th><th>Timescale</th><th>Person</th><th className="num">Max turns</th><th className="num">Played</th></tr></thead>
          <tbody>
            {data?.rows.map((r: any) => (
              <tr key={r.id} className="click" onClick={() => nav(`/cases/${r.id}`)}>
                <td className="mono nowrap">{r.id}</td>
                <td>{r.title}<div className="chips mt8">{(r.topics || []).slice(0, 4).map((t: string) => <Chip key={t}>{t}</Chip>)}{!r.runnable && <Chip kind="warn">needs {r.capabilities.includes("image") ? "image" : "map"} assets</Chip>}{r.variants > 0 && <Chip>fan-out ×{r.variants}</Chip>}</div></td>
                <td>{r.difficulty}</td><td>{r.severity}</td><td>{r.timescale}</td>
                <td className="small">{r.knowledge_level} · {r.objective_clarity}</td>
                <td className="num">{r.max_user_turns}</td>
                <td className="num">{r.played ? `${r.played.n} × ${r.played.systems} sys` : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="row" style={{ padding: 12 }}>
          <button className="small" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
          <span className="small muted">page {page + 1} of {data ? Math.max(1, Math.ceil(data.total / 100)) : 1}</span>
          <button className="small" disabled={!data || (page + 1) * 100 >= data.total} onClick={() => setPage(page + 1)}>Next</button>
        </div>
      </div>
    </div>
  );
}
