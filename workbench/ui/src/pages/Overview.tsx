import { Link, useNavigate } from "react-router-dom";
import { PairedBars } from "../charts";
import { Empty, fmt, label, Progress, Score, Status, Tile, useData } from "../lib";

export default function Overview() {
  const { data: st } = useData("/api/status", { poll: true, ms: 5000 });
  const { data: runs } = useData<any[]>("/api/runs", { poll: true, ms: 5000 });
  const { data: board } = useData<any[]>("/api/leaderboard", { poll: true, ms: 15000 });
  const nav = useNavigate();
  const active = (runs || []).filter((r) => r.job);
  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Overview</h1>
          <div className="sub">
            Each benchmark case is played as a conversation between a simulated person and the system under test. Then two things are graded:
            the <b>transcript</b> (did the assistant say the right things?) and the person's <b>final plan</b> (did the right things actually get through?).
          </div>
        </div>
        <div className="row"><Link className="btn" to="/how">How it works</Link><Link className="btn primary" to="/runs/new">New run</Link></div>
      </div>

      {st && (
        <div className="grid4 mb16">
          <Tile label="Runs" value={fmt.n(st.counts.runs, 0)} hint={`${active.length} running now`} />
          <Tile label="Conversations played and judged" value={fmt.n(st.counts.conversations, 0)} />
          <Tile label="Model calls recorded" value={fmt.compact(st.counts.calls)} hint={`${fmt.compact(st.counts.tokens)} tokens`} />
          <Tile label="Spent on batch judging" value={`$${(st.counts.batch_spend || 0).toFixed(2)}`} hint={st.counts.approvals_pending ? `${st.counts.approvals_pending} wave(s) waiting for approval` : "no waves waiting for approval"} />
        </div>
      )}

      {active.length > 0 && (
        <div className="card mb16">
          <div className="card-head"><h2>Running</h2></div>
          {active.map((r) => (
            <div key={r.id} className="row mb8" style={{ cursor: "pointer" }} onClick={() => nav(`/runs/${r.id}`)}>
              <div style={{ width: 360 }}><b>{r.name}</b> <span className="muted small">({r.job})</span></div>
              <div style={{ flex: 1 }}><Progress p={r.progress} /></div>
              <div className="small num muted" style={{ width: 140, textAlign: "right" }}>{r.progress.done || 0} / {r.progress.total} conversations</div>
            </div>
          ))}
        </div>
      )}

      <div className="grid2">
        <div className="card">
          <div className="card-head"><h2>Systems</h2><span className="small muted">mean score per case, all runs, by harness and harness version (h1, h2…)</span></div>
          {!board ? null : board.length === 0 ? <Empty>No judged conversations yet.</Empty> : (
            <>
              <PairedBars
                series={[{ label: "Transcript score", color: "var(--s1)" }, { label: "Plan score", color: "var(--s2)" }]}
                rows={board.slice(0, 12).map((b, i) => ({
                  key: String(i), label: `${b.system} · ${(b.harness.version || "").split(".").pop()}`, values: [b.transcript.score, b.plan.score],
                  detail: <div className="muted">{b.cases} cases · judges {b.harness.judges.map(label).join(", ")}</div>,
                }))}
              />
              <div className="explain mt8">
                A gap between the bars is the interesting part. <b>Transcript above plan</b>: the assistant said the right things but they did not get through to this person.
                <b> Plan above transcript</b>: the person ended up fine despite the assistant, usually because of what they already knew.
              </div>
            </>
          )}
        </div>
        <div className="card">
          <div className="card-head"><h2>Recent runs</h2><Link to="/runs" className="small">All runs</Link></div>
          {!runs ? null : runs.length === 0 ? <Empty>No runs yet. <Link to="/runs/new">Start one</Link>.</Empty> : (
            <table>
              <thead><tr><th>Run</th><th>Status</th><th className="num">Conversations</th><th className="num">Best transcript</th></tr></thead>
              <tbody>
                {runs.slice(0, 8).map((r) => {
                  const best = Object.values(r.summary as Record<string, any>).map((s) => s.transcript).filter((x) => x !== null && x !== undefined);
                  return (
                    <tr key={r.id} className="click" onClick={() => nav(`/runs/${r.id}`)}>
                      <td><b>#{r.id}</b> {r.name}<div className="small muted">{fmt.when(r.created)}</div></td>
                      <td><Status s={r.job ? "running" : r.status} /></td>
                      <td className="num">{r.progress.done || 0} / {r.progress.total}</td>
                      <td className="num">{best.length ? <Score x={Math.max(...best)} /> : "–"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
