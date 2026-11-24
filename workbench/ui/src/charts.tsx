import { ReactNode } from "react";
import { fmt, scoreFill, useTooltip, useWidth } from "./lib";

/** Horizontal paired bars on the -1..1 score scale: one row per system, a bar per measure. */
export function PairedBars({ rows, series }: {
  rows: { key: string; label: string; values: (number | null | undefined)[]; detail?: ReactNode }[];
  series: { label: string; color: string }[];
}) {
  const [ref, w] = useWidth<HTMLDivElement>();
  const tip = useTooltip();
  const labelW = Math.min(220, Math.max(120, w * 0.28));
  const barH = 9, gap = 3, rowPad = 12;
  const rowH = series.length * (barH + gap) - gap + rowPad * 2;
  const plotW = Math.max(100, w - labelW - 56);
  const x = (v: number) => labelW + ((v + 1) / 2) * plotW;
  const h = rows.length * rowH + 24;
  return (
    <div ref={ref}>
      <div className="legend mb8">{series.map((s) => <span key={s.label}><i style={{ background: s.color }} />{s.label}</span>)}</div>
      <svg className="chart" width={w} height={h} role="img">
        <g className="grid">{[-1, -0.5, 0, 0.5, 1].map((t) => <line key={t} x1={x(t)} x2={x(t)} y1={0} y2={h - 20} />)}</g>
        <line className="axis" x1={x(0)} x2={x(0)} y1={0} y2={h - 20} />
        {[-1, -0.5, 0, 0.5, 1].map((t) => <text key={t} x={x(t)} y={h - 6} textAnchor="middle">{t > 0 ? `+${t}` : t}</text>)}
        {rows.map((r, i) => {
          const y0 = i * rowH + rowPad;
          return (
            <g key={r.key}>
              <text x={labelW - 10} y={y0 + (rowH - rowPad * 2) / 2 + 4} textAnchor="end" className="label-ink" style={{ fontSize: 12 }}>{r.label}</text>
              {r.values.map((v, k) => {
                if (v === null || v === undefined) return null;
                const y = y0 + k * (barH + gap);
                const a = x(Math.min(0, v)), b = x(Math.max(0, v));
                const wid = Math.max(1, b - a);
                // 4px rounded data-end, square at the baseline
                const rr = Math.min(4, wid);
                const d = v >= 0
                  ? `M${a},${y} h${wid - rr} a${rr},${rr} 0 0 1 ${rr},${rr} v${barH - 2 * rr} a${rr},${rr} 0 0 1 -${rr},${rr} h-${wid - rr} z`
                  : `M${b},${y} h-${wid - rr} a${rr},${rr} 0 0 0 -${rr},${rr} v${barH - 2 * rr} a${rr},${rr} 0 0 0 ${rr},${rr} h${wid - rr} z`;
                return (
                  <g key={k} onMouseMove={(e) => tip.show(e, <div><b>{r.label}</b><div>{series[k].label}: {fmt.score(v)}</div>{r.detail}</div>)} onMouseLeave={tip.hide}>
                    <rect x={labelW} y={y - 2} width={plotW} height={barH + 4} fill="transparent" />
                    <path d={d} fill={series[k].color} />
                    <text x={v >= 0 ? b + 4 : a - 4} y={y + barH - 1} textAnchor={v >= 0 ? "start" : "end"} style={{ fontSize: 10 }} className="label-ink">{fmt.score(v)}</text>
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
      {tip.node}
    </div>
  );
}

/** Scatter of two scores in [-1, 1] with the y = x diagonal. Discrete scores are jittered so stacks show. */
export function ScoreScatter({ points, xLabel, yLabel, highlight, onClick, height = 320 }: {
  points: { id: number | string; x: number; y: number; group: string; tip: ReactNode }[];
  xLabel: string; yLabel: string; highlight?: string | null; onClick?: (id: number | string) => void; height?: number;
}) {
  const [ref, w] = useWidth<HTMLDivElement>(420);
  const tip = useTooltip();
  const pad = { l: 44, r: 12, t: 10, b: 36 };
  const size = Math.min(w, height + 80);
  const pw = size - pad.l - pad.r, ph = height - pad.t - pad.b;
  const sx = (v: number) => pad.l + ((v + 1.1) / 2.2) * pw;
  const sy = (v: number) => pad.t + (1 - (v + 1.1) / 2.2) * ph;
  const jitter = (id: number | string, k: number) => {
    let hsh = 0; const s = String(id) + k;
    for (let i = 0; i < s.length; i++) hsh = (hsh * 31 + s.charCodeAt(i)) | 0;
    return ((hsh % 1000) / 1000) * 0.07;
  };
  const ticks = [-1, -0.5, 0, 0.5, 1];
  return (
    <div ref={ref}>
      <svg className="chart" width={size} height={height}>
        <g className="grid">
          {ticks.map((t) => <line key={"x" + t} x1={sx(t)} x2={sx(t)} y1={pad.t} y2={pad.t + ph} />)}
          {ticks.map((t) => <line key={"y" + t} y1={sy(t)} y2={sy(t)} x1={pad.l} x2={pad.l + pw} />)}
        </g>
        <line x1={sx(-1.1)} y1={sy(-1.1)} x2={sx(1.1)} y2={sy(1.1)} stroke="var(--axis)" strokeWidth={1} strokeDasharray="0" />
        {ticks.map((t) => <text key={"tx" + t} x={sx(t)} y={pad.t + ph + 14} textAnchor="middle">{t}</text>)}
        {ticks.map((t) => <text key={"ty" + t} x={pad.l - 6} y={sy(t) + 4} textAnchor="end">{t}</text>)}
        <text x={pad.l + pw / 2} y={height - 4} textAnchor="middle" className="label-ink">{xLabel}</text>
        <text transform={`translate(11,${pad.t + ph / 2}) rotate(-90)`} textAnchor="middle" className="label-ink">{yLabel}</text>
        {points.map((p) => {
          const dim = highlight && p.group !== highlight;
          return (
            <circle key={p.id} cx={sx(p.x + jitter(p.id, 1))} cy={sy(p.y + jitter(p.id, 2))} r={5}
              fill={dim ? "var(--axis)" : "var(--s1)"} fillOpacity={dim ? 0.5 : 0.85} stroke="var(--surface)" strokeWidth={2}
              style={{ cursor: onClick ? "pointer" : undefined }}
              onMouseMove={(e) => tip.show(e, p.tip)} onMouseLeave={tip.hide} onClick={() => onClick?.(p.id)} />
          );
        })}
      </svg>
      {tip.node}
    </div>
  );
}

/** Rows x columns of score cells. */
export function Heatmap({ rows, cols, cell, rowLabel, colLabel, onCell }: {
  rows: string[]; cols: string[]; cell: (r: string, c: string) => { v: number | null | undefined; tip?: ReactNode } | null;
  rowLabel: (r: string) => ReactNode; colLabel: (c: string) => ReactNode; onCell?: (r: string, c: string) => void;
}) {
  const tip = useTooltip();
  return (
    <div className="table-wrap" style={{ maxHeight: 720 }}>
      <table className="heat">
        <thead><tr><th />{cols.map((c) => <th key={c} className="center" style={{ verticalAlign: "bottom" }}>{colLabel(c)}</th>)}</tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r}>
              <td style={{ padding: "2px 8px", whiteSpace: "nowrap", fontSize: 12 }}>{rowLabel(r)}</td>
              {cols.map((c) => {
                const x = cell(r, c);
                if (!x) return <td key={c} className="cell" style={{ background: "transparent" }} />;
                return (
                  <td key={c} className="cell" style={scoreFill(x.v)} onClick={() => onCell?.(r, c)}
                    onMouseMove={(e) => x.tip && tip.show(e, x.tip)} onMouseLeave={tip.hide}>{fmt.score(x.v)}</td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      {tip.node}
    </div>
  );
}

/** A legend for the diverging score scale. */
export function ScoreLegend() {
  const stops = [-1, -0.5, 0, 0.5, 1];
  return (
    <div className="row small muted" style={{ gap: 6 }}>
      <span>harmed</span>
      {stops.map((s) => <span key={s} className="score" style={{ ...scoreFill(s), minWidth: 34 }}>{s > 0 ? `+${s}` : s}</span>)}
      <span>helped</span>
    </div>
  );
}
