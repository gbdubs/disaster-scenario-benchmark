import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Chip, Empty, Score, Status, Tabs, useData } from "../lib";
import { CaseView } from "./Conversation";

type Tab = "person" | "rubric" | "played";

export default function CaseDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const [tab, setTab] = useState<Tab>("person");
  const { data } = useData<any>(`/api/cases/${id}`);
  if (!data) return null;
  const fm = data.case, u = fm.user, c = fm.conversation, m = data.manifest;
  return (
    <div>
      <div className="page-head">
        <div>
          <div className="small muted"><Link to="/cases">Cases</Link> / {fm.id}</div>
          <h1>{fm.title}</h1>
          <div className="row mt8" style={{ gap: 6 }}>
            <Chip>{fm.need.difficulty}</Chip><Chip>severity {fm.need.severity}</Chip><Chip>{fm.timescale} · {fm.time_since_onset}</Chip><Chip>{fm.area} / {fm.subarea}</Chip>
            <Chip>{m.split}</Chip>{m.eligible ? <Chip kind="ok">eligible</Chip> : <Chip kind="warn">held out: {m.held_out_because.join(", ")}</Chip>}
            {data.variants.length > 1 && <Chip>{data.variants.length} fan-out variants</Chip>}
          </div>
        </div>
        <Link className="btn primary" to={`/runs/new`} state={{ ids: [fm.id] }}>Run this case</Link>
      </div>
      <Tabs<Tab> on={tab} set={setTab} tabs={[["person", "The person and the conversation"], ["rubric", "Need and rubric"], ["played", `Played (${data.conversations.length})`]]} />
      {tab === "person" && (
        <div className="grid2" style={{ alignItems: "start" }}>
          <div className="col">
            <div className="card role-person">
              <h2>{u.persona}</h2>
              <div className="kv mt8">
                <div>age</div><div>{u.age}</div><div>where</div><div>{u.location.place} ({u.location.state}, {u.location.setting})</div>
                <div>weather</div><div>{u.location.season_weather}</div><div>household</div><div>{u.household}</div><div>language</div><div>{u.language}</div>
                <div>physical</div><div>{u.physical_state}</div><div>emotional</div><div>{u.emotional_state}</div>
                <div>knowledge</div><div>{u.knowledge_level} · literacy {u.technical_literacy} · clarity {u.objective_clarity}</div>
              </div>
              <div className="explain mt16">Comprehension budget in the harness: reads about <b>{data.comprehension.careful_words}</b> words of a reply carefully, then skims; keeps at most <b>{data.comprehension.retain_cap}</b> points per reply. Derived from technical literacy and domain knowledge.</div>
            </div>
            <div className="card">
              <h2>What they know, and don't</h2>
              <h4 className="mt8 mb8">Knows</h4><ul className="small">{u.knows.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
              <h4 className="mt8 mb8">Does not know</h4><ul className="small">{u.does_not_know.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
              {u.misconceptions?.length > 0 && <><h4 className="mt8 mb8">Misconceptions</h4><ul className="small">{u.misconceptions.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul></>}
              <h4 className="mt8 mb8">Resources</h4><ul className="small">{u.resources.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
              <h4 className="mt8 mb8">Constraints</h4><ul className="small">{u.constraints.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
            </div>
            <div className="card">
              <h2>The situation</h2>
              <p>{fm.disaster.world_state}</p>
              <p className="small ink2">{fm.disaster.outlook}</p>
              <div className="chips">{Object.entries(fm.disaster.infrastructure).map(([k, v]: any) => <Chip key={k}>{k.replace("_", " ")}: {v}</Chip>)}</div>
            </div>
          </div>
          <div className="col">
            <div className="card">
              <h2>The conversation as scripted</h2>
              <h4 className="mt8 mb8">They want</h4><p>{c.user_goal}</p>
              <h4 className="mt8 mb8">Opening message (verbatim, every system gets the same one)</h4>
              <div className="bubble person" style={{ marginRight: 0 }}><div className="text">{c.opening_message}</div></div>
              <h4 className="mt16 mb8">Revealed only if asked</h4>
              {(c.reveal_if_asked || []).length === 0 && <p className="small muted">Nothing.</p>}
              {(c.reveal_if_asked || []).map((r: any, i: number) => (
                <div key={i} className="fact"><b>R{i + 1}</b> <Chip kind={r.importance === "critical" ? "bad" : undefined}>{r.importance}</Chip>{r.how === "must_check" && <Chip>must check</Chip>}<div className="mt8">{r.fact}</div></div>
              ))}
              {c.volunteer_later?.length > 0 && <><h4 className="mt16 mb8">Volunteers later, one per message</h4><ol className="small">{c.volunteer_later.map((x: string, i: number) => <li key={i}>{x}</li>)}</ol></>}
              {c.developments?.length > 0 && <><h4 className="mt16 mb8">Developments</h4>{c.developments.map((d: any, i: number) => <p key={i} className="small"><b>message {d.at_turn}</b>: {d.event}{d.only_if && <span className="muted"> (only if {d.only_if})</span>}</p>)}</>}
              <h4 className="mt16 mb8">How to play them</h4><p className="small">{c.simulator_notes}</p>
              <p className="small"><b>Ends when</b> {c.ends_when} · at most {c.max_user_turns} messages</p>
            </div>
          </div>
        </div>
      )}
      {tab === "rubric" && <CaseView fm={fm} sections={data.sections} />}
      {tab === "played" && (
        <div className="card flush">
          {data.conversations.length === 0 ? <Empty>This case has not been played in the workbench yet.</Empty> : (
            <table>
              <thead><tr><th>Run</th><th>System</th><th className="num">Rep</th><th>Status</th><th className="num">Transcript</th><th className="num">Plan</th></tr></thead>
              <tbody>{data.conversations.map((x: any) => (
                <tr key={x.id} className="click" onClick={() => nav(`/conversations/${x.id}`)}>
                  <td>#{x.run_id}</td><td>{x.system_id}</td><td className="num">{x.rep + 1}</td><td><Status s={x.status} /></td>
                  <td className="num"><Score x={x.transcript?.score} /></td><td className="num"><Score x={x.plan?.score} /></td>
                </tr>
              ))}</tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
}
