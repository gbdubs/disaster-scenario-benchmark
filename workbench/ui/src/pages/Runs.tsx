import { Link, useNavigate } from "react-router-dom";
import { Empty, fmt, label, Progress, Score, Status, useData } from "../lib";

export default function Runs() {
  const { data: runs } = useData<any[]>("/api/runs", { poll: true, ms: 4000 });
  const nav = useNavigate();
  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Runs</h1>
          <div className="sub">A run plays a set of cases against one or more systems, a fixed number of times each, with one assignment of the person, comprehension and judge roles. Its configuration, endpoints included, is frozen when it is created.</div>
        </div>
        <Link className="btn primary" to="/runs/new">New run</Link>
      </div>
      <div className="card flush">
        {!runs ? null : runs.length === 0 ? <Empty>No runs yet.</Empty> : (
          <table>
            <thead>
              <tr><th>Run</th><th>Status</th><th style={{ width: 160 }}>Progress</th><th>Systems (transcript / plan score)</th><th>Harness</th><th className="num">Cases × reps</th><th>Created</th></tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id} className="click" onClick={() => nav(`/runs/${r.id}`)}>
                  <td><b>#{r.id}</b> {r.name}{r.notes && <div className="small muted" style={{ maxWidth: 360 }}>{r.notes.slice(0, 140)}{r.notes.length > 140 ? "…" : ""}</div>}</td>
                  <td><Status s={r.job ? "running" : r.status} /></td>
                  <td><Progress p={r.progress} /><div className="tiny muted num mt8">{r.progress.done || 0} / {r.progress.total}{r.progress.error ? ` · ${r.progress.error} errors` : ""}</div></td>
                  <td>
                    {r.systems.map((s: string) => (
                      <div key={s} className="row small" style={{ gap: 6, marginBottom: 2 }}>
                        <Score x={r.summary[s]?.transcript} /><Score x={r.summary[s]?.plan} /><span>{s}</span>
                      </div>
                    ))}
                  </td>
                  <td className="small ink2">
                    <div>person: {label(r.roles.person)}</div>
                    <div>comprehension: {label(r.roles.takeaway)}</div>
                    <div>judges: {r.roles.judges.map(label).join(", ")}</div>
                  </td>
                  <td className="num">{r.n_cases} × {r.repeats}</td>
                  <td className="small nowrap">{fmt.when(r.created)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
