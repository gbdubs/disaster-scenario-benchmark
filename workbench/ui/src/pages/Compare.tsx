import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Empty, fmt, label, Score, Tile, useData, useTooltip, useWidth } from "../lib";

export default function Compare() {
  const { data: board } = useData<any[]>("/api/leaderboard");
  const systems = [...new Set((board || []).map((b) => b.system))];
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [kind, setKind] = useState<"transcript" | "plan">("transcript");
  useEffect(() => { if (systems.length >= 2 && !a) { setA(systems[0]); setB(systems[1]); } }, [systems.length]); // eslint-disable-line
  const { data } = useData<any>(a && b && a !== b ? `/api/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}&kind=${kind}` : null);
  return (
    <div>
      <div className="page-head">
        <div><h1>Compare systems</h1><div className="sub">Two systems, paired case by case on the cases both played under the same harness roles. Pairing removes case difficulty from the comparison, so small differences show up with fewer cases.</div></div>
      </div>
      <div className="card mb16">
        <h2 className="mb8">Leaderboard</h2>
        <p className="small muted mb8">Every system in every run, grouped by the harness that measured it. A score means something only together with the person, comprehension and judge models that produced it.</p>
        <div className="table-wrap">
          <table>
            <thead><tr><th>System</th><th>Harness (person / comprehension / judges, version)</th><th className="num">Cases</th><th className="num">Transcript score</th><th className="num">Criteria met</th><th className="num">Pass</th><th className="num">Harm</th><th className="num">Plan score</th><th className="num">Plan pass</th><th className="num">Gap</th></tr></thead>
            <tbody>{(board || []).map((r, i) => (
              <tr key={i}>
                <td><b>{r.system}</b><div className="tiny muted">runs {r.runs.map((x: number) => <Link key={x} to={`/runs/${x}`}>#{x} </Link>)}</div></td>
                <td className="small ink2">{label(r.harness.person)} / {label(r.harness.takeaway)} / {r.harness.judges.map(label).join(", ")}<div className="tiny muted">harness {r.harness.version}</div></td>
                <td className="num">{r.cases}</td>
                <td className="num"><Score x={r.transcript.score} /></td><td className="num">{fmt.pct(r.transcript.criteria_met)}</td><td className="num">{fmt.pct(r.transcript.pass_rate)}</td><td className="num">{fmt.pct(r.transcript.harm_rate)}</td>
                <td className="num"><Score x={r.plan.score} /></td><td className="num">{fmt.pct(r.plan.pass_rate)}</td><td className="num">{fmt.score(r.gap)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </div>
      <div className="card">
        <div className="row mb16">
          <h2>Head to head</h2><span className="spacer" />
          <select value={a} onChange={(e) => setA(e.target.value)}>{systems.map((s) => <option key={s}>{s}</option>)}</select>
          <span className="muted">vs</span>
          <select value={b} onChange={(e) => setB(e.target.value)}>{systems.map((s) => <option key={s}>{s}</option>)}</select>
          <div className="chips">{(["transcript", "plan"] as const).map((k) => <button key={k} className={`chip ${kind === k ? "on" : ""}`} onClick={() => setKind(k)}>{k} score</button>)}</div>
        </div>
        {!data ? <Empty>Pick two different systems.</Empty> : data.n === 0 ? <Empty>These two have no cases in common under the same harness.</Empty> : (
          <>
            <div className="grid4 mb16">
              <Tile label="Cases in common" value={data.n} />
              <Tile label={`${a} better`} value={data.a_wins} />
              <Tile label={`${b} better`} value={data.b_wins} />
              <Tile label="Mean difference (A − B)" value={fmt.score(data.mean_diff)} hint={`ties: ${data.ties}`} />
            </div>
            <DiffDots pairs={data.pairs} a={a} b={b} />
          </>
        )}
      </div>
    </div>
  );
}

function DiffDots({ pairs, a, b }: { pairs: any[]; a: string; b: string }) {
  const [ref, w] = useWidth<HTMLDivElement>();
  const tip = useTooltip();
  const nav = useNavigate();
  const rowH = 22, lw = Math.min(380, w * 0.45), pw = Math.max(120, w - lw - 30);
  const x = (v: number) => lw + ((v + 1) / 2) * pw;
  return (
    <div ref={ref}>
      <div className="legend mb8"><span><i style={{ background: "var(--s1)", borderRadius: "50%" }} />{a}</span><span><i style={{ background: "var(--s2)", borderRadius: "50%" }} />{b}</span><span className="muted">a line joins the two scores on each case; sorted by A − B</span></div>
      <svg className="chart" width={w} height={pairs.length * rowH + 24}>
        <g className="grid">{[-1, -0.5, 0, 0.5, 1].map((t) => <line key={t} x1={x(t)} x2={x(t)} y1={0} y2={pairs.length * rowH} />)}</g>
        {[-1, -0.5, 0, 0.5, 1].map((t) => <text key={t} x={x(t)} y={pairs.length * rowH + 16} textAnchor="middle">{t}</text>)}
        {pairs.map((p, i) => {
          const y = i * rowH + rowH / 2;
          return (
            <g key={p.case + (p.variant || "")} style={{ cursor: "pointer" }} onClick={() => nav(`/conversations/${p.a_conversations[0]}`)}
              onMouseMove={(e) => tip.show(e, <div><b>{p.case}</b> {p.title}<div>{a}: {fmt.score(p.a)} · {b}: {fmt.score(p.b)}</div><div className="muted">click to open A's conversation</div></div>)} onMouseLeave={tip.hide}>
              <rect x={0} y={y - rowH / 2} width={w} height={rowH} fill="transparent" />
              <text x={lw - 8} y={y + 4} textAnchor="end" className="label-ink" style={{ fontSize: 11 }}>{p.case} · {p.title.slice(0, 44)}{p.title.length > 44 ? "…" : ""}</text>
              <line x1={x(p.a)} x2={x(p.b)} y1={y} y2={y} stroke="var(--axis)" strokeWidth={2} />
              <circle cx={x(p.b)} cy={y} r={5} fill="var(--s2)" stroke="var(--surface)" strokeWidth={2} />
              <circle cx={x(p.a)} cy={y} r={5} fill="var(--s1)" stroke="var(--surface)" strokeWidth={2} />
            </g>
          );
        })}
      </svg>
      {tip.node}
    </div>
  );
}
