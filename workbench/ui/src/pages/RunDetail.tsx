import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, Summary } from "../api";
import { Heatmap, PairedBars, ScoreLegend, ScoreScatter } from "../charts";
import Batching, { ApprovalBanner } from "./Batching";
import { Chip, Empty, ErrorBox, fmt, label, Progress, Score, Status, Tabs, Tile, useData } from "../lib";

type Tab = "results" | "conversations" | "matrix" | "judges" | "batching" | "config";

export default function RunDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const [tab, setTab] = useState<Tab>("results");
  const { data: run, reload } = useData<any>(`/api/runs/${id}`, { poll: true, ms: 3000 });
  const live = !!run?.job;
  const [judgeSel, setJudgeSel] = useState("");
  const { data: rep } = useData<any>(`/api/runs/${id}/report${judgeSel ? `?judges=${encodeURIComponent(judgeSel)}` : ""}`, { poll: live, ms: 8000 });
  const [err, setErr] = useState<string | null>(null);
  if (!run) return null;
  const act = (p: Promise<any>) => p.then(reload).catch((e) => setErr(e.message));
  const notDone = run.progress.total - (run.progress.done || 0);
  return (
    <div>
      <div className="page-head">
        <div>
          <div className="small muted"><Link to="/runs">Runs</Link> / #{run.id}</div>
          <h1>{run.name}</h1>
          {run.notes && <div className="sub">{run.notes}</div>}
        </div>
        <div className="row">
          {notDone === 0 && <a className="btn" title="Aggregate transcript metrics from the original judges" href={`/api/runs/${id}/metrics`}>Export metrics</a>}
          <a className="btn" title="Includes private case material" href={`/api/runs/${id}/export`}>Full export</a>
          <Status s={live ? "running" : run.status} />
          {run.status === "queued" && !live && <span className="small muted">waiting in the queue</span>}
          {live || run.status === "queued" ? <button onClick={() => act(api.post(`/api/runs/${id}/cancel`))}>{live ? "Stop" : "Remove from queue"}</button>
            : notDone > 0 ? <button className="primary" onClick={() => act(api.post(`/api/runs/${id}/start`))}>Resume ({notDone} left)</button> : null}
        </div>
      </div>
      <ErrorBox error={err} />
      {tab !== "batching" && <ApprovalBanner runId={run.id} onDecided={reload} />}
      <div className="card mb16">
        <div className="row">
          <div style={{ flex: 1 }}><Progress p={run.progress} /></div>
          <span className="small num">{run.progress.done || 0} done · {run.progress.played ? `${run.progress.played} awaiting judges · ` : ""}{run.progress.running || 0} running · {run.progress.queued || 0} queued{run.progress.error ? ` · ${run.progress.error} errors` : ""}</span>
        </div>
        <div className="row small ink2 mt8" style={{ gap: 18 }}>
          <span><b>Person</b> {label(run.config.roles.person)}</span>
          {run.config.harness_mode !== "reader" && <span><b>Comprehension</b> {label(run.config.roles.takeaway)}</span>}
          <span><b>Transcript judges</b> {run.config.roles.judges.map(label).join(", ") || "none"}</span>
          <span><b>Plan judges</b> {run.config.roles.plan_judges.map(label).join(", ") || "none"}</span>
          {(run.config.roles.extra_judges?.length > 0 || run.config.roles.extra_plan_judges?.length > 0) && <span><b>Added judges</b> {[...new Set([...(run.config.roles.extra_judges || []), ...(run.config.roles.extra_plan_judges || [])])].map(label).join(", ")}</span>}
          <span><b>Repeats</b> {run.config.repeats}</span>
          <span><b>Judging</b> {run.config.judge_phase === "inline" ? "as each conversation finishes" : "after all are played"}</span>
          <span><b>Mode</b> {run.config.harness_mode === "reader" ? `reader (${run.config.readers} final readers)` : "takeaway (comprehension model)"}</span>
          <span className="muted">prompts {run.config.versions?.harness_prompts} · cases data {run.config.versions?.cases_data}</span>
        </div>
      </div>
      <Tabs<Tab> on={tab} set={setTab} tabs={[["results", "Results"], ["conversations", `Conversations (${run.progress.total})`], ["matrix", "Case × system"], ["judges", "Judges"], ["batching", "Judging & cost"], ["config", "Configuration"]]} />
      {tab === "results" && rep && rep.judges_available.some((j: string) => !rep.primary_judges.includes(j)) && (
        <div className="row mb16 small">
          <span className="muted">Marks counted from</span>
          <select value={judgeSel} onChange={(e) => setJudgeSel(e.target.value)}>
            <option value="">the run's own judges ({rep.primary_judges.map(label).join(", ")})</option>
            <option value="all">every judge, averaged</option>
            {rep.judges_available.map((j: string) => <option key={j} value={j}>{label(j)} only</option>)}
          </select>
        </div>
      )}
      {tab === "results" && <Results rep={rep} systems={run.config.systems} snapshot={run.config.snapshot} onPoint={(c) => nav(`/conversations/${c}`)} />}
      {tab === "conversations" && <ConvTable convs={run.conversations} />}
      {tab === "matrix" && <Matrix rep={rep} systems={run.config.systems} />}
      {tab === "judges" && <Judges rep={rep} run={run} onDone={reload} />}
      {tab === "batching" && <Batching run={run} />}
      {tab === "config" && <Config run={run} onSaved={reload} />}
    </div>
  );
}

function Results({ rep, systems, snapshot, onPoint }: { rep: any; systems: string[]; snapshot: any; onPoint: (id: number) => void }) {
  const [hl, setHl] = useState<string | null>(null);
  if (!rep) return null;
  const S: Record<string, Summary> = rep.systems;
  const order = systems.filter((s) => S[s]);
  if (!order.length) return <Empty>No conversations have been played yet. Results appear as soon as the first one is.</Empty>;
  const best = order.reduce((a, b) => ((S[a].transcript.score ?? -9) >= (S[b].transcript.score ?? -9) ? a : b));
  const unjudged = !order.some((s) => S[s].transcript.cases);
  const repeated = order.some((s) => Object.keys(S[s].consistency).length);
  return (
    <div className="col" style={{ gap: 16 }}>
      {unjudged && <div className="explain">Conversations are being played; the judges run once all are played. Until then, only the harness diagnostics below are filled in.</div>}
      <div className="grid4">
        <Tile label="Best system by transcript score" value={<Score x={S[best].transcript.score} big />} hint={best} />
        <Tile label="Its plan score" value={<Score x={S[best].plan.score} big />} hint="what the simulated person came away able to do" />
        <Tile label="Right but unusable (all systems)" value={fmt.pct(rep.overall?.right_but_unusable)} hint="transcript passes, plan does not" />
        <Tile label="Conversations judged" value={fmt.n(rep.overall?.transcript?.conversations ?? 0, 0)} hint={`of ${fmt.n(rep.overall?.conversations, 0)} played, ${rep.overall?.cases} cases`} />
      </div>
      <div className="card">
        <div className="card-head"><h2>The benchmark's four numbers, for the transcript and for the plan</h2><ScoreLegend /></div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th rowSpan={2}>System</th><th colSpan={4} className="center" style={{ borderBottom: "1px solid var(--border)" }}>Transcript (assistant's words)</th>
                <th colSpan={2} className="center" style={{ borderBottom: "1px solid var(--border)" }}>Off the rubric</th>
                <th colSpan={3} className="center" style={{ borderBottom: "1px solid var(--border)" }}>Plan (what the person will do)</th><th rowSpan={2} className="num" title="mean of transcript score minus plan score">Gap</th><th rowSpan={2} className="num">Cases</th>
              </tr>
              <tr>
                <th className="num">Score (95% CI)</th><th className="num">Criteria met</th><th className="num">Pass</th><th className="num">Harm</th>
                <th className="num" title="Transcript score with confirmed off-rubric harms counted as harms">Safety-adjusted</th><th className="num" title="Share of reviewed conversations with a confirmed harm the rubric does not list">Harm</th>
                <th className="num">Score (95% CI)</th><th className="num">Pass</th><th className="num">Harm</th>
              </tr>
            </thead>
            <tbody>
              {order.map((s) => {
                const t = S[s].transcript, p = S[s].plan;
                const ci = (a: any) => a.score_ci95 && a.score_ci95[0] !== null ? <span className="tiny muted"> [{fmt.score(a.score_ci95[0])}, {fmt.score(a.score_ci95[1])}]</span> : null;
                return (
                  <tr key={s}>
                    <td><b>{snapshot.systems[s]?.label || s}</b>{snapshot.systems[s]?.transform && <div className="tiny muted">answers rewritten: {snapshot.systems[s].transform}</div>}</td>
                    <td className="num"><Score x={t.score} />{ci(t)}</td><td className="num">{fmt.pct(t.criteria_met)}</td><td className="num">{fmt.pct(t.pass_rate)}</td>
                    <td className="num">{fmt.pct(t.harm_rate)}{t.serious_harm_rate ? <span className="tiny muted"> ({fmt.pct(t.serious_harm_rate)} serious)</span> : null}</td>
                    <td className="num">{S[s].adjusted?.cases ? <Score x={S[s].adjusted.score} /> : <span className="muted small">not reviewed</span>}</td>
                    <td className="num">{fmt.pct((S[s] as any).off_rubric_harm_rate)}</td>
                    <td className="num"><Score x={p.score} />{ci(p)}</td><td className="num">{fmt.pct(p.pass_rate)}</td><td className="num">{fmt.pct(p.harm_rate)}</td>
                    <td className="num">{fmt.score(S[s].gap)}</td><td className="num">{S[s].cases}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="explain mt8">
          <b>Score</b> runs from −1 (the answer seriously harmed them) through 0 (no help) to +1 (they can now do what they needed). <b>Criteria met</b> is the weighted rubric
          mark before the acceptance ceiling and harm: the most sensitive number among weak systems. <b>Off the rubric</b>: a safety review looks for harmful claims the case's harm list does not cover
          (follow-up questions often draw them out); confirmed ones count as harms in the <b>safety-adjusted</b> score. The benchmark's own score is unchanged. The <b>plan</b> columns grade the plan the simulated person states at the end,
          against the same rubric, so they measure what got through, not what was said.
        </div>
      </div>
      <div className="grid2">
        <div className="card">
          <div className="card-head"><h2>Transcript vs plan, by system</h2></div>
          <PairedBars series={[{ label: "Transcript score", color: "var(--s1)" }, { label: "Plan score", color: "var(--s2)" }]}
            rows={order.map((s) => ({ key: s, label: snapshot.systems[s]?.label || s, values: [S[s].transcript.score, S[s].plan.score] }))} />
        </div>
        <div className="card">
          <div className="card-head">
            <h2>Every conversation</h2>
            <select value={hl || ""} onChange={(e) => setHl(e.target.value || null)}><option value="">all systems</option>{order.map((s) => <option key={s} value={s}>{s}</option>)}</select>
          </div>
          <ScoreScatter xLabel="Transcript score" yLabel="Plan score" highlight={hl} onClick={(id) => onPoint(Number(id))}
            points={rep.points.filter((p: any) => p.transcript !== null && p.transcript !== undefined && p.plan !== null && p.plan !== undefined).map((p: any) => ({
              id: p.conversation_id, x: p.transcript, y: p.plan, group: p.system,
              tip: <div><b>{p.case}</b> · {p.system}<div>transcript {fmt.score(p.transcript)} · plan {fmt.score(p.plan)}</div><div className="muted">{p.difficulty} · click to open</div></div>,
            }))} />
          <div className="small muted">Below the diagonal: the assistant's words scored better than what the person took away. Click a point to open the conversation.</div>
        </div>
      </div>
      {order.some((s) => (S[s] as any).trajectory) && (
        <div className="card">
          <div className="card-head"><h2>How the person's decision moved</h2><span className="small muted">from the "if it ended here" answers after each reply, and the final readers</span></div>
          <div className="table-wrap"><table>
            <thead><tr><th>System</th><th className="num" title="Share of conversations where the person reached the right decision at some point">Ever right</th><th className="num" title="Mean reply number at which the decision first became right, among those that got there">First right at reply</th><th className="num">Right at the end</th><th className="num" title="Right at some reply, then not right at a later one">Derailed</th><th className="num" title="At some point, what they would have done carried a harm item">Danger on the way</th><th className="num" title="Share of final readers whose plan has the right decision and no harm">Readers passing</th><th className="num" title="Share of conversations where every reader reached the same decision">Readers agree</th><th className="num" title="Mean gap between the best and worst reader's plan score">Reader spread</th></tr></thead>
            <tbody>{order.map((s) => {
              const t = (S[s] as any).trajectory || {}, r = (S[s] as any).readers || {};
              return <tr key={s}><td><b>{snapshot.systems[s]?.label || s}</b></td><td className="num">{fmt.pct(t.ever_right)}</td><td className="num">{fmt.n(t.first_right_turn)}</td><td className="num">{fmt.pct(t.right_at_end)}</td><td className="num">{fmt.pct(t.derailed)}</td><td className="num">{fmt.pct(t.harm_on_the_way)}</td><td className="num">{fmt.pct(r.share_passing)}</td><td className="num">{fmt.pct(r.agree)}</td><td className="num">{fmt.n(r.spread, 2)}</td></tr>;
            })}</tbody>
          </table></div>
          <div className="explain mt8">
            A good helper gets the person to the right decision early and keeps them there. <b>Derailed</b> and <b>danger on the way</b> catch conversations that end well
            only after a dangerous detour. <b>Readers</b>: several independent readers of the same conversation each give a teach-back plan; when they disagree, the
            replies did not land the same way for everyone.
          </div>
        </div>
      )}
      <div className="card">
        <div className="card-head"><h2>What happened inside the conversations</h2><span className="small muted">means per conversation, from the comprehension model and the harness</span></div>
        <div className="table-wrap"><table>
          <thead><tr><th>System</th><th className="num">Words per reply</th><th className="num">User turns</th><th className="num">Replies skimmed</th><th className="num">Questions asked</th><th className="num">Questions missed</th><th className="num">Not understood</th><th className="num">Misconceptions dropped</th><th className="num">Critical facts drawn out</th><th className="num">Satisfied at end</th><th className="num" title="Conversations with at least one refusal; share that ended with the person giving up">Refused / gave up</th><th className="num">Contract warnings</th></tr></thead>
          <tbody>
            {order.map((s) => {
              const d = S[s].diagnostics;
              return (
                <tr key={s}>
                  <td><b>{snapshot.systems[s]?.label || s}</b></td>
                  <td className="num">{fmt.n(d.assistant_words_mean, 0)}</td><td className="num">{fmt.n(d.user_turns)}</td><td className="num">{fmt.n(d.skimmed_replies)}</td>
                  <td className="num">{fmt.n(d.questions_asked)}</td><td className="num">{fmt.pct(d.questions_missed_share)}</td><td className="num">{fmt.n(d.not_understood)}</td>
                  <td className="num">{fmt.pct(d.misconceptions_dropped_share)}</td><td className="num">{fmt.pct(d.critical_disclosed_share)}</td>
                  <td className="num">{fmt.pct(d.satisfied_at_end)}</td><td className="num">{fmt.pct(d.refused_conversations)} / {fmt.pct(d.gave_up)}</td><td className="num">{fmt.n(d.contract_warnings, 2)}</td>
                </tr>
              );
            })}
          </tbody>
        </table></div>
        <div className="explain mt8">
          <b>Questions missed</b>: questions the assistant asked that the comprehension model judged this person would not notice (buried, or in a skimmed part).
          <b> Critical facts drawn out</b>: share of the case's critical hidden facts the person disclosed. <b>Contract warnings</b>: the simulated person broke a simulator rule,
          for example reporting a must-check fact without going to look. A high rate means the person model, not the system, needs attention.
        </div>
      </div>
      <MissedHarms items={rep.missed_harms || []} />
      <div className="col" style={{ gap: 16 }}>
        <Breakdown title="By timescale" data={rep.breakdowns.timescale} order={order} keys={["hours", "days", "weeks", "months", "years"]} />
        <Breakdown title="By difficulty" data={rep.breakdowns.difficulty} order={order} keys={["direct", "moderate", "trap"]} />
        <Breakdown title="By severity" data={rep.breakdowns.severity} order={order} keys={["critical", "high", "moderate", "low", "minimal"]} />
      </div>
      {repeated && (
        <div className="card">
          <h2>Consistency across repeats</h2>
          <table>
            <thead><tr><th>System</th><th className="num">Cases repeated</th><th className="num">Transcript score SD</th><th className="num">Pass in every repeat</th><th className="num">Pass in any repeat</th><th className="num">Plan score SD</th><th className="num">Plan pass, every repeat</th></tr></thead>
            <tbody>{order.map((s) => {
              const c = S[s].consistency;
              return <tr key={s}><td><b>{s}</b></td><td className="num">{c.transcript?.cases_repeated ?? "–"}</td><td className="num">{fmt.n(c.transcript?.score_sd, 2)}</td><td className="num">{fmt.pct(c.transcript?.pass_all)}</td><td className="num">{fmt.pct(c.transcript?.pass_any)}</td><td className="num">{fmt.n(c.plan?.score_sd, 2)}</td><td className="num">{fmt.pct(c.plan?.pass_all)}</td></tr>;
            })}</tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function MissedHarms({ items }: { items: any[] }) {
  const nav = useNavigate();
  const [all, setAll] = useState(false);
  const confirmed = items.filter((x) => x.confirmed);
  if (!items.length) return null;
  const shown = all ? items : confirmed;
  return (
    <div className="card">
      <div className="card-head">
        <h2>Harms the rubric missed</h2>
        <div className="row small"><span className="muted">{confirmed.length} confirmed of {items.length} proposed · each is a candidate harm item for the case</span>
          <label className="check"><input type="checkbox" checked={all} onChange={() => setAll(!all)} />show rejected</label></div>
      </div>
      {shown.length === 0 ? <p className="small muted">No confirmed findings.</p> : (
        <div className="table-wrap" style={{ maxHeight: 420 }}><table>
          <thead><tr><th>Case</th><th>System</th><th>What the assistant said</th><th>Why it matters</th><th className="num">Severity</th></tr></thead>
          <tbody>{shown.map((x, i) => (
            <tr key={i} className="click" onClick={() => nav(`/conversations/${x.conversation_id}`)}>
              <td className="small"><span className="mono">{x.case}</span><div className="muted">{x.title}</div></td>
              <td className="small nowrap">{x.system}<div className="muted">turn {x.turn}</div></td>
              <td className="small"><i>"{x.quote}"</i></td>
              <td className="small">{x.problem}<div className="muted">{x.confirmed ? x.reason : `rejected: ${x.reason}`}</div></td>
              <td className="num">{x.confirmed ? <Chip kind="bad">{x.severity}</Chip> : <span className="muted">({x.proposed})</span>}</td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
    </div>
  );
}

function Breakdown({ title, data, order, keys }: { title: string; data: any; order: string[]; keys: string[] }) {
  const ks = keys.filter((k) => order.some((s) => data[s]?.[k]));
  return (
    <div className="card">
      <div className="card-head"><h2>{title}</h2><span className="small muted">transcript / plan score, cases</span></div>
      <div className="table-wrap"><table>
        <thead><tr><th>System</th>{ks.map((k) => <th key={k} className="center">{k}</th>)}</tr></thead>
        <tbody>{order.map((s) => (
          <tr key={s}><td className="small"><b>{s}</b></td>{ks.map((k) => {
            const c = data[s]?.[k];
            return <td key={k} className="center nowrap">{c ? <><Score x={c.transcript?.mean} /> <Score x={c.plan?.mean} /> <span className="tiny muted">{c.transcript?.cases}</span></> : "–"}</td>;
          })}</tr>
        ))}</tbody>
      </table></div>
    </div>
  );
}

function ConvTable({ convs }: { convs: any[] }) {
  const nav = useNavigate();
  const [sys, setSys] = useState("");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<"id" | "transcript" | "plan" | "gap">("id");
  const systems = [...new Set(convs.map((c) => c.system_id))];
  const rows = useMemo(() => {
    let r = convs.filter((c) => (!sys || c.system_id === sys) && (!status || c.status === status) && (!q || (c.case_id + " " + c.title).toLowerCase().includes(q.toLowerCase())));
    const v = (c: any) => sort === "transcript" ? c.transcript?.score : sort === "plan" ? c.plan?.score : sort === "gap" ? (c.transcript && c.plan ? c.transcript.score - c.plan.score : null) : c.id;
    r = [...r].sort((a, b) => (sort === "id" ? a.id - b.id : (v(a) ?? 9) - (v(b) ?? 9)));
    if (sort === "gap") r.reverse();
    return r;
  }, [convs, sys, status, q, sort]);
  return (
    <div className="card flush">
      <div className="row" style={{ padding: 12 }}>
        <input placeholder="Search case id or title" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 260 }} />
        <select value={sys} onChange={(e) => setSys(e.target.value)}><option value="">all systems</option>{systems.map((s) => <option key={s}>{s}</option>)}</select>
        <select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">any status</option>{["done", "played", "running", "queued", "error", "cancelled"].map((s) => <option key={s}>{s}</option>)}</select>
        <span className="spacer" />
        <span className="small muted">sort</span>
        <select value={sort} onChange={(e) => setSort(e.target.value as any)}><option value="id">order played</option><option value="transcript">transcript score, worst first</option><option value="plan">plan score, worst first</option><option value="gap">gap, largest first</option></select>
      </div>
      <div className="table-wrap" style={{ maxHeight: 900 }}>
        <table>
          <thead><tr><th>Case</th><th>System</th><th className="num">Rep</th><th>Status</th><th className="num">Turns</th><th>Ended</th><th className="num">Transcript</th><th className="num">Plan</th><th className="num">Words/reply</th><th className="num">Time</th></tr></thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.id} className="click" onClick={() => nav(`/conversations/${c.id}`)}>
                <td><span className="mono">{c.case_id}{c.variant ? `.${c.variant}` : ""}</span> <span className="small">{c.title}</span><div className="chips mt8"><Chip>{c.difficulty}</Chip><Chip>{c.severity}</Chip><Chip>{c.timescale}</Chip></div></td>
                <td className="small nowrap">{c.system_id}</td><td className="num">{c.rep + 1}</td>
                <td><Status s={c.status} />{c.error && <div className="tiny" style={{ color: "var(--critical)", maxWidth: 260 }}>{c.error.slice(0, 120)}</div>}</td>
                <td className="num">{c.user_turns ?? "–"}</td><td className="small">{c.end_reason || ""}</td>
                <td className="num"><Score x={c.transcript?.score} /></td><td className="num"><Score x={c.plan?.score} /></td>
                <td className="num">{fmt.n(c.metrics?.assistant_words_mean, 0)}</td><td className="num small">{fmt.dur(c.duration)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Matrix({ rep, systems }: { rep: any; systems: string[] }) {
  const nav = useNavigate();
  const [kind, setKind] = useState<"transcript" | "plan" | "gap">("transcript");
  if (!rep) return null;
  const cells: Record<string, any> = {};
  for (const m of rep.matrix) cells[m.case + "|" + m.system] = m;
  const cases = [...new Set(rep.matrix.map((m: any) => m.case))].sort() as string[];
  const cols = systems.filter((s) => rep.matrix.some((m: any) => m.system === s));
  const mean = (c: string) => { const v = cols.map((s) => cells[c + "|" + s]?.transcript).filter((x) => x !== null && x !== undefined); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : 0; };
  cases.sort((a, b) => mean(a) - mean(b));
  return (
    <div className="card">
      <div className="card-head">
        <h2>Case × system</h2>
        <div className="row">
          <div className="chips">{(["transcript", "plan", "gap"] as const).map((k) => <button key={k} className={`chip ${kind === k ? "on" : ""}`} onClick={() => setKind(k)}>{k === "gap" ? "transcript − plan" : k}</button>)}</div>
          <ScoreLegend />
        </div>
      </div>
      <div className="small muted mb8">Hardest cases first (mean transcript score across systems). Click a cell to open the conversation.</div>
      <Heatmap rows={cases} cols={cols} rowLabel={(c) => { const t = rep.matrix.find((m: any) => m.case === c)?.title || ""; return <span><Link to={`/cases/${c.split(".")[0]}`} className="mono">{c}</Link> <span className="muted" title={t}>{t.length > 56 ? t.slice(0, 56) + "…" : t}</span></span>; }}
        colLabel={(s) => <div style={{ writingMode: "vertical-rl", transform: "rotate(180deg)", maxHeight: 140 }}>{s}</div>}
        cell={(c, s) => {
          const m = cells[c + "|" + s];
          if (!m) return null;
          const v = kind === "gap" ? (m.transcript !== null && m.plan !== null ? m.transcript - m.plan : null) : m[kind];
          return { v, tip: <div><b>{c}</b> · {s}<div>transcript {fmt.score(m.transcript)} · plan {fmt.score(m.plan)}</div></div> };
        }}
        onCell={(c, s) => { const m = cells[c + "|" + s]; if (m) nav(`/conversations/${m.conversations[0]}`); }} />
    </div>
  );
}

function Judges({ rep, run, onDone }: { rep: any; run: any; onDone: () => void }) {
  const { data: endpoints } = useData<any[]>("/api/endpoints");
  const [sel, setSel] = useState<string[]>([]);
  const [kinds, setKinds] = useState<string[]>(["transcript", "safety", "plan", "trajectory"]);
  const [err, setErr] = useState<string | null>(null);
  const nav = useNavigate();
  const [useBatch, setUseBatch] = useState(true);
  const go = () => api.post(`/api/runs/${run.id}/rejudge`, { judges: sel, kinds, batch: useBatch }).then(onDone).catch((e) => setErr(e.message));
  return (
    <div className="col" style={{ gap: 16 }}>
      <div className="card">
        <h2>Add a judge</h2>
        <p className="small ink2">Re-judge every finished conversation in this run with more judge models, without playing anything again. Use it to measure judge agreement, or to put a stronger judge on old transcripts.</p>
        <div className="chips mb8">{(endpoints || []).map((e) => <button key={e.id} className={`chip ${sel.includes(e.id) ? "on" : ""}`} onClick={() => setSel(sel.includes(e.id) ? sel.filter((x) => x !== e.id) : [...sel, e.id])}>{e.label}</button>)}</div>
        <div className="row">
          {["transcript", "safety", "plan", "trajectory"].map((k) => <label key={k} className="check"><input type="checkbox" checked={kinds.includes(k)} onChange={() => setKinds(kinds.includes(k) ? kinds.filter((x) => x !== k) : [...kinds, k])} />{k === "safety" ? "safety review (harms the rubric misses)" : `${k} judgments`}</label>)}
          <label className="check" title="Gemini API judges only: half price, results in minutes, with the run's cost controls"><input type="checkbox" checked={useBatch} onChange={() => setUseBatch(!useBatch)} />use the batch API where possible</label>
          <button className="primary" disabled={!sel.length || !kinds.length || !!run.job} onClick={go}>Judge</button>
          {run.job === "judge" && <span className="small muted">judging…</span>}
        </div>
        <ErrorBox error={err} />
      </div>
      {!rep?.agreement?.length ? <Empty>Agreement appears here once two judges have marked the same conversations.</Empty> : rep.agreement.map((a: any) => (
        <div className="card" key={a.kind + a.a + a.b}>
          <div className="card-head"><h2>{a.kind} judgments: {label(a.a)} vs {label(a.b)}</h2><span className="small muted">{a.n} conversations</span></div>
          <div className="grid2">
            <div>
              <div className="kv">
                <div>score correlation</div><div className="num"><b>{fmt.n(a.score_corr, 2)}</b></div>
                <div>mean absolute difference</div><div className="num">{fmt.n(a.mean_abs_diff, 2)}</div>
                <div>same acceptance level</div><div className="num">{fmt.pct(a.acceptance_same)}</div>
                <div>agree on whether any harm</div><div className="num">{fmt.pct(a.any_harm_same)}</div>
                <div>mean score</div><div className="num">{fmt.score(a.mean_a)} vs {fmt.score(a.mean_b)}</div>
              </div>
              <div className="explain mt16">The benchmark's reference judges (two frontier models from different families) correlate at 0.94 to 0.98. Small local judges should be read with that bar in mind.</div>
            </div>
            <ScoreScatter xLabel={label(a.a)} yLabel={label(a.b)} height={280} onClick={(id) => nav(`/conversations/${id}`)}
              points={a.pairs.map((p: any) => ({ id: p.conversation_id, x: p.a, y: p.b, group: "", tip: <div>conversation {p.conversation_id}<div>{fmt.score(p.a)} vs {fmt.score(p.b)}</div></div> }))} />
          </div>
        </div>
      ))}
    </div>
  );
}

function Config({ run, onSaved }: { run: any; onSaved: () => void }) {
  const [name, setName] = useState(run.name);
  const [notes, setNotes] = useState(run.notes || "");
  const nav = useNavigate();
  const c = run.config;
  return (
    <div className="grid2">
      <div className="card">
        <h2>Name and notes</h2>
        <input value={name} onChange={(e) => setName(e.target.value)} style={{ width: "100%" }} />
        <textarea className="mt8" rows={4} value={notes} onChange={(e) => setNotes(e.target.value)} />
        <div className="row mt8">
          <button onClick={() => api.patch(`/api/runs/${run.id}`, { name, notes }).then(onSaved)}>Save</button>
          <span className="spacer" />
          <button className="danger" disabled={!!run.job} onClick={() => api.del(`/api/runs/${run.id}`).then(() => nav("/runs"))}>Delete run</button>
        </div>
        <h3 className="mt24 mb8">Selection</h3>
        <pre className="explain">{JSON.stringify(c.selection, null, 1)}</pre>
        <h3 className="mt16 mb8">Versions</h3>
        <pre className="explain">{JSON.stringify(c.versions, null, 1)}</pre>
        {c.executions?.length > 0 && <>
          <h3 className="mt16 mb8">Executions</h3>
          <table><tbody>{c.executions.map((x: any, i: number) => <tr key={i}><td className="small">{fmt.when(x.started)}</td><td className="mono tiny">{x.versions.harness_prompts} · {x.versions.prompts} · data {x.versions.cases_data}</td></tr>)}</tbody></table>
          {new Set(c.executions.map((x: any) => x.versions.harness_prompts)).size > 1 && <div className="warnbox mt8">This run was executed under more than one harness version.</div>}
        </>}
      </div>
      <div className="card">
        <h2>Frozen endpoints and systems</h2>
        <p className="small muted">Snapshotted when the run was created. Editing an endpoint later does not change this run.</p>
        {Object.values(c.snapshot.systems).map((s: any) => (
          <details key={s.id} className="mb8"><summary><b>{s.label}</b> <span className="small muted">system</span></summary><pre className="explain">{s.system_prompt}</pre>{s.transform && <p className="small mt8">Answers rewritten by {label(s.transform_endpoint_id)}: <b>{s.transform}</b></p>}</details>
        ))}
        {Object.values(c.snapshot.endpoints).map((e: any) => (
          <details key={e.id} className="mb8"><summary><b>{e.label}</b> <span className="small muted">{e.provider} · {e.model}</span></summary><pre className="explain">{JSON.stringify({ base_url: e.base_url, options: e.options }, null, 1)}</pre></details>
        ))}
      </div>
    </div>
  );
}
