import { useEffect, useState } from "react";
import { api } from "../api";
import { Chip, Empty, ErrorBox, fmt, label, useData } from "../lib";

const money = (x: number | null | undefined, d = 2) => (x === null || x === undefined ? "–" : `$${x.toFixed(d)}`);
const ROLE: Record<string, string> = { judge: "transcript judge", safety_find: "safety review: find", safety_verify: "safety review: verify", plan_judge: "plan judge", trajectory_judge: "trajectory judge" };

function stateChip(st: string | null) {
  const s = (st || "").replace("BATCH_STATE_", "").replace("JOB_STATE_", "").toLowerCase();
  const kind = s.includes("succeeded") ? "ok" : s.includes("fail") || s.includes("expired") ? "bad" : s.includes("cancel") ? "warn" : "on";
  return <Chip kind={kind as any}>{s || "unknown"}</Chip>;
}

/** Banner shown on every tab of a run while a batch wave waits for a decision. */
export function ApprovalBanner({ runId, onDecided }: { runId: number; onDecided?: () => void }) {
  const { data, reload } = useData<any>(`/api/runs/${runId}/batching`, { poll: true, ms: 4000 });
  const [err, setErr] = useState<string | null>(null);
  const pending = (data?.approvals || []).filter((a: any) => a.status === "pending");
  if (!pending.length) return null;
  const decide = (wave: number, approve: boolean) =>
    api.post(`/api/runs/${runId}/approvals/${wave}`, { approve }).then(() => { reload(); onDecided?.(); }).catch((e) => setErr(e.message));
  return (
    <div className="approvalbox mb16">
      {pending.map((a: any) => (
        <div key={a.wave} className="row">
          <b>Batch wave {a.wave} is waiting for your approval.</b>
          <span>{a.requests} requests, estimated <b>{money(a.est_cost)}</b>; {a.reason}. Spent so far {money(data.spent)}{data.budget_usd != null ? ` of a ${money(data.budget_usd)} budget` : ""}.</span>
          <span className="spacer" />
          <button className="primary" onClick={() => decide(a.wave, true)}>Approve and send</button>
          <button onClick={() => decide(a.wave, false)}>Reject (stop judging)</button>
        </div>
      ))}
      <ErrorBox error={err} />
    </div>
  );
}

export default function Batching({ run }: { run: any }) {
  const live = !!run.job;
  const { data, reload } = useData<any>(`/api/runs/${run.id}/batching`, { poll: live, ms: 4000 });
  const [budget, setBudget] = useState<string>("");
  const [threshold, setThreshold] = useState<string>("");
  const [saved, setSaved] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [now, setNow] = useState(Date.now() / 1000);
  useEffect(() => { if (data) { setBudget(data.budget_usd ?? ""); setThreshold(data.approve_above_usd ?? ""); } }, [data?.budget_usd, data?.approve_above_usd]); // eslint-disable-line
  useEffect(() => { const h = setInterval(() => setNow(Date.now() / 1000), 1000); return () => clearInterval(h); }, []);
  if (!data) return null;
  const req = data.requests || {};
  const total = Object.values(req).reduce((a: number, r: any) => a + r.n, 0) as number;
  const est = Object.entries(req).filter(([k]) => !["done", "error"].includes(k)).reduce((a: number, [, r]: any) => a + r.est, 0) as number;
  const pct = data.budget_usd ? Math.min(100, (100 * data.spent) / data.budget_usd) : null;
  const save = () => api.patch(`/api/runs/${run.id}/controls`, { budget_usd: budget, approve_above_usd: threshold })
    .then(() => { setSaved(true); setTimeout(() => setSaved(false), 1500); reload(); }).catch((e) => setErr(e.message));
  return (
    <div className="col" style={{ gap: 16 }}>
      <div className="grid4">
        <div className="tile"><div className="label">Spent on batch judging</div><div className="value">{money(data.spent, 3)}</div>
          {pct !== null && <><div className="progress mt8"><div style={{ width: `${pct}%`, background: pct > 90 ? "var(--critical)" : "var(--accent)" }} /></div><div className="hint">{pct.toFixed(0)}% of the {money(data.budget_usd)} budget</div></>}
          {pct === null && <div className="hint">no budget set</div>}
        </div>
        <div className="tile"><div className="label">Queued or in flight (estimate)</div><div className="value">{money(est, 3)}</div><div className="hint">{total} batch requests in all</div></div>
        <div className="tile"><div className="label">Waves</div><div className="value">{new Set((data.batches || []).map((b: any) => b.wave)).size}</div><div className="hint">{(data.batches || []).length} batches</div></div>
        <div className="tile"><div className="label">Judging</div><div className="value" style={{ fontSize: 18 }}>{data.judge_phase === "batch" ? "batch" : (data.batches || []).length ? "batch (added judges)" : data.judge_phase || "after play"}</div><div className="hint">{data.status}</div></div>
      </div>
      <ApprovalBanner runId={run.id} onDecided={reload} />
      <div className="card">
        <div className="card-head"><h2>Cost controls</h2><span className="small muted">read before every wave, so changes apply to the rest of this run</span></div>
        <div className="row">
          <label className="field">Budget for this run's batches (USD; empty for none)<input type="number" step="0.5" min="0" value={budget} onChange={(e) => setBudget(e.target.value)} style={{ width: 140 }} /></label>
          <label className="field">Ask before any wave estimated above (USD; empty never asks)<input type="number" step="0.5" min="0" value={threshold} onChange={(e) => setThreshold(e.target.value)} style={{ width: 140 }} /></label>
          <button onClick={save}>{saved ? "Saved" : "Save"}</button>
          {live && <button className="danger" onClick={() => api.post(`/api/runs/${run.id}/cancel`).then(reload)}>Stop judging and cancel batches</button>}
        </div>
        <ErrorBox error={err} />
        <p className="small muted mt8">Each wave is estimated before it is sent: prompt tokens from the request text, output from what this judge produced on earlier calls of the same kind, at batch prices (half the interactive rate). A wave that would exceed the budget, or is estimated above the threshold, waits here for a decision. Actual costs come from the token counts the API reports for each request.</p>
      </div>
      <div className="card flush">
        <div className="card-head"><h2>Batches</h2><span className="small muted">one per model per wave; waves follow the dependencies (transcript and safety findings, then verifications, then plan and trajectory)</span></div>
        {!(data.batches || []).length ? <Empty>No batches yet.</Empty> : (
          <div className="table-wrap"><table>
            <thead><tr><th>Wave</th><th>Batch</th><th>Model</th><th>State</th><th className="num">Requests</th><th className="num">Succeeded</th><th className="num">Failed</th><th className="num">Elapsed</th><th className="num">Estimated</th><th className="num">Actual</th></tr></thead>
            <tbody>{data.batches.map((b: any) => (
              <tr key={b.name}>
                <td className="num">{b.wave}</td><td className="mono tiny">{b.name.replace("batches/", "").slice(0, 14)}…</td><td className="small">{label(b.endpoint_id)}</td>
                <td>{stateChip(b.state)}{b.error && <div className="tiny" style={{ color: "var(--critical)" }}>{b.error}</div>}</td>
                <td className="num">{b.requests}</td><td className="num">{b.succeeded}</td><td className="num">{b.failed || ""}</td>
                <td className="num">{fmt.dur((b.finished || now) - b.created)}</td><td className="num">{money(b.est_cost, 3)}</td><td className="num">{b.finished ? money(b.cost, 3) : "…"}</td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </div>
      <div className="grid2">
        <div className="card">
          <h2 className="mb8">Requests</h2>
          <table><tbody>{Object.entries(req).map(([k, r]: any) => <tr key={k}><td>{k}</td><td className="num">{r.n}</td><td className="num small muted">est {money(r.est, 3)}</td><td className="num">{k === "done" ? money(r.cost, 3) : ""}</td></tr>)}</tbody></table>
        </div>
        <div className="card">
          <h2 className="mb8">Cost by judge</h2>
          {!(data.by_role || []).length ? <p className="small muted">Nothing back yet.</p> : (
            <table>
              <thead><tr><th>Judge</th><th className="num">Calls</th><th className="num">Prompt</th><th className="num" title="Share of prompt tokens served from the API's prompt cache">Cached</th><th className="num">Output</th><th className="num">Cost</th></tr></thead>
              <tbody>{data.by_role.map((r: any) => (
                <tr key={r.role}><td className="small">{ROLE[r.role] || r.role}</td><td className="num">{r.n}</td><td className="num">{fmt.n(r.prompt, 0)}</td>
                  <td className="num">{r.prompt ? fmt.pct(r.cached / r.prompt) : "–"}</td><td className="num">{fmt.n(r.output, 0)}</td><td className="num">{money(r.cost, 3)}</td></tr>
              ))}</tbody>
            </table>
          )}
          <p className="small muted mt8">Output includes thinking, which is most of the cost. Prompts are ordered so a case's fixed material comes first and requests for the same case are sent together, which helps the API's automatic caching.</p>
        </div>
      </div>
      {(data.approvals || []).length > 0 && (
        <div className="card">
          <h2 className="mb8">Decisions</h2>
          <table><thead><tr><th>Wave</th><th>Decision</th><th className="num">Requests</th><th className="num">Estimate</th><th>Why</th></tr></thead>
            <tbody>{data.approvals.map((a: any) => <tr key={a.wave}><td className="num">{a.wave}</td><td><Chip kind={a.status === "rejected" ? "bad" : a.status === "pending" ? "warn" : "ok"}>{a.status === "auto" ? "sent automatically" : a.status}</Chip></td><td className="num">{a.requests}</td><td className="num">{money(a.est_cost, 3)}</td><td className="small">{a.reason}</td></tr>)}</tbody>
          </table>
        </div>
      )}
    </div>
  );
}
