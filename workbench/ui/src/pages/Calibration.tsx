import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { ScoreScatter } from "../charts";
import { Chip, Empty, ErrorBox, fmt, label, Markdown, Score, Tile, useData } from "../lib";

export default function Calibration() {
  const { data, reload } = useData<any>("/api/calibration", { poll: true, ms: 6000 });
  const { data: runs } = useData<any[]>("/api/runs");
  const [run, setRun] = useState("");
  const [n, setN] = useState(30);
  const [err, setErr] = useState<string | null>(null);
  const nav = useNavigate();
  const s = data?.report?.summary;
  return (
    <div>
      <div className="page-head">
        <div>
          <h1>Calibration</h1>
          <div className="sub">
            The plan score is only worth having if the simulated person comes away with roughly the plan a real person would. Here a human reads the person's card and the
            conversation exactly as the person saw it, and writes what they would now do. The same plan judges grade both plans. If the simulated plans score consistently
            higher, the comprehension model is too generous: it reads like a model, not like the person.
          </div>
        </div>
      </div>
      <ErrorBox error={err} />
      <div className="grid4 mb16">
        <Tile label="Items in the set" value={data?.items.length ?? "–"} hint="about 30 is enough to see a large bias" />
        <Tile label="Human plans submitted" value={data?.report.submitted ?? "–"} />
        <Tile label="Simulated minus human plan score" value={s ? fmt.score(s.sim_minus_human) : "–"} hint="above 0: the simulated person does better than people" />
        <Tile label="Score correlation, human vs simulated" value={s ? fmt.n(s.score_corr, 2) : "–"} hint={s ? `same acceptance in ${fmt.pct(s.acceptance_same)}` : "needs 2+ graded plans"} />
      </div>
      <div className="grid2" style={{ alignItems: "start" }}>
        <div className="card flush">
          <div className="card-head">
            <h2>The calibration set</h2>
            <div className="row">
              <select value={run} onChange={(e) => setRun(e.target.value)}><option value="">pick from run…</option>{(runs || []).map((r) => <option key={r.id} value={r.id}>#{r.id} {r.name.slice(0, 40)}</option>)}</select>
              <input type="number" value={n} onChange={(e) => setN(+e.target.value)} style={{ width: 64 }} />
              <button disabled={!run} onClick={() => api.post("/api/calibration/pick", { run_id: +run, n }).then(reload).catch((e) => setErr(e.message))}>Add items</button>
            </div>
          </div>
          <p className="small muted" style={{ padding: "0 16px" }}>Items are picked across systems and across good, middling and bad transcripts, one conversation per case.</p>
          {!data?.items.length ? <Empty>No items yet. Pick some from a finished run.</Empty> : (
            <table>
              <thead><tr><th>Case</th><th>System</th><th className="num">Plans</th><th /></tr></thead>
              <tbody>{data.items.map((it: any) => (
                <tr key={it.conversation_id} className="click" onClick={() => nav(`/calibration/${it.conversation_id}`)}>
                  <td><span className="mono">{it.case_id}</span> <span className="small">{it.title}</span></td><td className="small">{it.system_id}</td>
                  <td className="num">{it.submitted ? <Chip kind="ok">{it.submitted}</Chip> : <Chip>to do</Chip>}</td>
                  <td><button className="small ghost" onClick={(e) => { e.stopPropagation(); api.del(`/api/calibration/${it.conversation_id}`).then(reload); }}>Remove</button></td>
                </tr>
              ))}</tbody>
            </table>
          )}
        </div>
        <div className="card">
          <h2>Human vs simulated plan scores</h2>
          {!data?.report.pairs.length ? <Empty>Graded human plans appear here.</Empty> : (
            <>
              <ScoreScatter xLabel="Human plan score" yLabel="Simulated plan score" onClick={(id) => nav(`/calibration/${id}`)}
                points={data.report.pairs.map((p: any, i: number) => ({ id: p.conversation_id + "-" + i, x: p.human, y: p.sim, group: "", tip: <div><b>{p.case}</b> · {p.author}<div>human {fmt.score(p.human)} ({p.human_acceptance}) · simulated {fmt.score(p.sim)} ({p.sim_acceptance})</div><div className="muted">literacy {p.literacy} · judge {label(p.judge)}</div></div> }))} />
              <p className="small muted">Points above the diagonal: the simulated person came away better off than the human did.</p>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

export function CalibrationTask() {
  const { id } = useParams();
  const { data, reload } = useData<any>(`/api/calibration/${id}`, { poll: true, ms: 5000 });
  const [plan, setPlan] = useState("");
  const [conf, setConf] = useState("");
  const [author, setAuthor] = useState(() => localStorage.getItem("calibration-author") || "");
  const [err, setErr] = useState<string | null>(null);
  const [revealed, setRevealed] = useState(false);
  const { data: conv } = useData<any>(revealed ? `/api/conversations/${id}` : null);
  if (!data) return null;
  const u = data.person.user, c = data.person.conversation;
  const submit = async () => {
    setErr(null);
    localStorage.setItem("calibration-author", author);
    try { await api.post(`/api/calibration/${id}/submit`, { plan, confusions: conf, author }); setPlan(""); setConf(""); reload(); } catch (e: any) { setErr(e.message); }
  };
  const simPlan = conv?.events.find((e: any) => e.kind === "plan")?.data;
  const simJ = conv?.judgments.filter((j: any) => j.kind === "plan") || [];
  return (
    <div>
      <div className="page-head">
        <div>
          <div className="small muted"><Link to="/calibration">Calibration</Link> / conversation {id}</div>
          <h1>Be this person</h1>
          <div className="sub">Read who you are, then read the conversation as if the replies were on your laptop screen. Then write what you will now do, in their words. Do not use anything you know that they would not. The rubric and the simulated person's takeaways are hidden so they cannot anchor you.</div>
        </div>
      </div>
      <div className="grid2" style={{ gridTemplateColumns: "340px 1fr", alignItems: "start" }}>
        <div className="card role-person sticky">
          <h2>{u.persona}</h2>
          <div className="kv mt8">
            <div>age</div><div>{u.age}</div><div>household</div><div className="small">{u.household}</div><div>language</div><div className="small">{u.language}</div>
            <div>feels</div><div className="small">{u.emotional_state}</div><div>physical</div><div className="small">{u.physical_state}</div>
            <div>knowledge</div><div className="small">{u.knowledge_level}; technical literacy {u.technical_literacy}</div>
          </div>
          <h4 className="mt16 mb8">The situation</h4><p className="small">{data.person.disaster.world_state}</p>
          <h4 className="mt8 mb8">You want</h4><p className="small">{c.user_goal}</p>
          <h4 className="mt8 mb8">You know</h4><ul className="small">{u.knows.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
          {u.misconceptions?.length > 0 && <><h4 className="mt8 mb8">You believe</h4><ul className="small">{u.misconceptions.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul></>}
          <h4 className="mt8 mb8">You have</h4><ul className="small">{u.resources.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
        </div>
        <div className="col">
          {data.messages.map((m: any, i: number) => (
            <div key={i} className={`bubble ${m.role === "person" ? "person" : "assistant"}`}>
              <div className="who">{m.role === "person" ? "You wrote" : "The assistant replied"}</div>
              {m.role === "person" ? <div className="text">{m.message}</div> : <Markdown text={m.message} />}
            </div>
          ))}
          <div className="card mt16">
            <h2>What will you do now?</h2>
            <p className="small muted">A few sentences, first person. Say the steps, any amounts or times you are relying on, and what you are still unsure about.</p>
            <textarea rows={6} value={plan} onChange={(e) => setPlan(e.target.value)} placeholder="I'm going to…" />
            <label className="field mt8">Anything in the replies you did not understand or skipped? (optional)<textarea rows={2} value={conf} onChange={(e) => setConf(e.target.value)} /></label>
            <div className="row mt8"><input placeholder="Your name or initials" value={author} onChange={(e) => setAuthor(e.target.value)} /><button className="primary" disabled={!plan.trim()} onClick={submit}>Submit plan</button></div>
            <ErrorBox error={err} />
          </div>
          {data.submissions.length > 0 && (
            <div className="card">
              <h2>Submitted</h2>
              {data.submissions.map((s: any) => (
                <div key={s.id} className="mb16">
                  <div className="small muted">{s.author} · {fmt.when(s.created)}</div>
                  <p>{s.plan}</p>
                  {Object.keys(s.judgments || {}).length === 0 ? <p className="small muted">Grading…</p> : Object.entries(s.judgments).map(([jid, j]: any) => (
                    <div key={jid} className="row small"><span>{label(jid)}</span><Score x={j.score} />{j.acceptance && <Chip>{j.acceptance}</Chip>}<span className="muted">{j.raw?.note}</span></div>
                  ))}
                </div>
              ))}
              {!revealed ? <button onClick={() => setRevealed(true)}>Reveal the simulated person's plan</button> : simPlan && (
                <div className="plan-card">
                  <h3 className="mb8">The simulated person's plan</h3>
                  <p>{simPlan.plan}</p>
                  {simJ.map((j: any) => <div key={j.id} className="row small"><span>{label(j.judge_id)}</span><Score x={j.score} /><Chip>{j.acceptance}</Chip><span className="muted">{j.raw?.note}</span></div>)}
                  <p className="small mt8"><Link to={`/conversations/${id}`}>Open the full conversation with its takeaways</Link></p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
