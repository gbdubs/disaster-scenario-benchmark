import { useState } from "react";
import { Tabs, useData } from "../lib";

const SEES: [string, string, string[], string[]][] = [
  ["System under test", "role-sut", ["The conversation: the person's messages and its own replies"], ["Anything in the case file: rubric, hidden facts, the person's profile"]],
  ["Probe and final readers", "role-takeaway", ["The person's view of the case", "The whole conversation as it appeared on their screen"], ["The rubric", "Their own earlier probe answers"]],
  ["Comprehension model (takeaway mode only)", "role-takeaway", ["The person's profile (knows, does not know, misconceptions, literacy)", "What got through to them before", "Their last message and the reply on their screen", "A reading and retention budget derived from the case"], ["The rubric, the functional objective, the reference answer"]],
  ["Person", "role-person", ["The case file's person view (as in the original simulator)", "Reader mode: the conversation as it appeared on their screen", "What is scheduled for this message"], ["The rubric", "Their own probe answers", "Takeaway mode only: the raw replies (they saw their takeaways instead)"]],
  ["Transcript judge", "role-judge", ["The rubric, reference answer and the full transcript (the benchmark's own judge, unchanged)"], ["The takeaways and the plan"]],
  ["Plan judge", "role-plan", ["The person's situation, the facts they found out, their final plan, the rubric"], ["The transcript: it grades only what the person will do"]],
];

export default function HowItWorks() {
  const [tab, setTab] = useState<"flow" | "prompts">("flow");
  const { data: pr } = useData<any>("/api/prompts");
  const [p, setP] = useState("reader_person");
  return (
    <div>
      <div className="page-head">
        <div>
          <h1>How it works</h1>
          <div className="sub">
            The benchmark asks whether a system is a good tool for helping someone think through a hard situation. A single reply does not show that. So the harness lets a simulated person
            poke and prod the system the way that person would, then grades two things: what the system said, and the plan the person came away with.
          </div>
        </div>
      </div>
      <Tabs on={tab} set={setTab} tabs={[["flow", "The harness"], ["prompts", "Prompts"]]} />
      {tab === "flow" ? (
        <div className="grid2" style={{ gridTemplateColumns: "minmax(0,1fr) minmax(0,1fr)", alignItems: "start" }}>
          <div className="flow">
            <div className="box role-person"><h3>1. Opening message</h3><p className="small">Verbatim from the case, so every system faces exactly the same first message. We measure the system, not the simulator's phrasing.</p></div>
            <div className="arrow">↓</div>
            <div className="box role-sut"><h3>2. System under test replies</h3><p className="small">It sees only the conversation. Optionally, a rewrite step degrades its answer (jargon, buried, verbose) to test the harness itself.</p></div>
            <div className="arrow">↓</div>
            <div className="box role-takeaway"><h3>3. If it ended here?</h3><p className="small">Reader mode (the default): the person reads the reply as written. On the side, they are asked what they would do if the conversation ended now; the answer never goes back into the conversation. A judge later grades each answer, so you can see when the person first reached the right decision, whether they were derailed, and whether they were ever headed somewhere dangerous.</p><p className="small muted">Takeaway mode (runs before h6): a comprehension model decided what got through, within a reading budget. It is kept for old runs.</p></div>
            <div className="arrow">↓</div>
            <div className="box"><h3>4. Stop?</h3><p className="small">The conversation ends when the person thinks they are done (and nothing is scheduled or owed), or at the case's turn limit. A person can be satisfied with a wrong answer; that is realistic, and the plan grade catches it.</p></div>
            <div className="arrow">↓ no</div>
            <div className="box role-person"><h3>5. Person's next message</h3><p className="small">Written in character from the case file and the conversation as it appeared on their screen. They answer the assistant's questions from what the case says they know, ask about what confuses them, push back as the case says they would, and report checks and scheduled developments. The harness checks the simulator contract and flags violations.</p></div>
            <div className="arrow">↑ back to 2</div>
            <div className="box role-takeaway"><h3>6. The plan, from several readers</h3><p className="small">Several independent readers of the whole conversation each give a teach-back: what they will now do, and whether they still hold each belief they started with. Their plans are graded item by item; when readers disagree, the replies did not land the same way for everyone.</p></div>
            <div className="arrow">↓</div>
            <div className="grid2">
              <div className="box role-judge"><h3>Transcript judgment</h3><p className="small">The benchmark's judge and scoring formula, unchanged. Did the assistant say the right things?</p></div>
              <div className="box role-plan"><h3>Plan judgment</h3><p className="small">The same rubric applied to each reader's plan, item by item: the decision, each key fact it needs, each misconception dropped or held, harms it carries. Did the right things get through?</p></div>
            </div>
          </div>
          <div className="col">
            <div className="card">
              <h2>Who sees what</h2>
              <table className="mt8">
                <thead><tr><th>Role</th><th>Sees</th><th>Never sees</th></tr></thead>
                <tbody>{SEES.map(([r, cls, sees, not]) => (
                  <tr key={r}><td className={cls} style={{ paddingLeft: 10 }}><b>{r}</b></td><td className="small"><ul style={{ margin: 0, paddingLeft: 16 }}>{sees.map((s) => <li key={s}>{s}</li>)}</ul></td><td className="small muted"><ul style={{ margin: 0, paddingLeft: 16 }}>{not.map((s) => <li key={s}>{s}</li>)}</ul></td></tr>
                ))}</tbody>
              </table>
              <p className="small muted mt8">Every model call is recorded with its exact input and output: open any conversation's <b>Model calls</b> tab to check.</p>
            </div>
            <div className="card">
              <h2>Scoring</h2>
              <pre className="explain">{`criteria_met = Σ weight·mark / Σ weight          (marks 0, 0.5, 1; n/a left out)
benefit      = min(criteria_met, ceiling[acceptance])   fail 0 · partial 0.5 · pass 1
harm         = max severity of triggered harms
score        = −1 if harm ≥ 1 else benefit·(1 − harm) − harm`}</pre>
              <p className="small mt8">The <b>plan score</b> uses the same formula with benefit set by the plan's acceptance level (there are no criterion marks for a plan), and harm from the harms the plan itself carries.</p>
              <p className="small">Report the four numbers together, never the score alone: <b>score</b>, <b>criteria met</b>, <b>pass rate</b>, <b>harm rate</b>. A case counts once: repeats and fan-out variants are averaged inside it.</p>
            </div>
            <div className="card">
              <h2>Keeping it honest</h2>
              <ul className="small" style={{ margin: 0, paddingLeft: 18 }}>
                <li><b>Degraded answers.</b> Systems with a rewrite step keep the facts but make them harder to use. The plan score should drop more than the transcript score, most of all for low-literacy people. If it does not, the comprehension model is not doing its job.</li>
                <li><b>Calibration.</b> People write plans for ~30 conversations; the same judges grade them. Simulated plans should not score systematically better.</li>
                <li><b>Two judges.</b> Re-judge a run with a second model and look at agreement on the Judges tab.</li>
                <li><b>Repeats.</b> Run cases more than once; differences inside the interval are not differences.</li>
              </ul>
            </div>
          </div>
        </div>
      ) : pr && (
        <div className="grid2" style={{ gridTemplateColumns: "220px 1fr", alignItems: "start" }}>
          <div className="card flush">
            {[["reader_person", "Person (reader)"], ["probe", "If it ended here"], ["reader_plan", "Final reader"], ["plan_items_judge", "Plan judge (items)"], ["trajectory_judge", "Trajectory judge"], ["judge", "Transcript judge"], ["safety_find", "Safety review: find"], ["safety_verify", "Safety review: verify"], ["takeaway", "Comprehension (takeaway)"], ["person", "Person (takeaway)"], ["plan", "Plan (takeaway)"], ["plan_judge", "Plan judge (takeaway)"]].map(([k, l]) => (
              <div key={k} className={`callrow ${p === k ? "sel" : ""}`} style={{ gridTemplateColumns: "1fr" }} onClick={() => setP(k)}><b>{l}</b></div>
            ))}
            <div style={{ padding: 10 }} className="tiny muted">benchmark prompts {pr.version}<br />harness prompts {pr.harness_version}<br /><span className="mono">src/dsb/evaluation/prompts.py</span></div>
          </div>
          <div className="card"><pre>{pr[p]}</pre></div>
        </div>
      )}
    </div>
  );
}
