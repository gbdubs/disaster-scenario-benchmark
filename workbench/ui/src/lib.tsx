import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";

/** Fetch a URL, re-fetching every `ms` while `poll` is true. */
export function useData<T = any>(url: string | null, opts: { poll?: boolean; ms?: number } = {}) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  useEffect(() => {
    if (!url) return;
    let live = true;
    api.get<T>(url).then((d) => { if (live) { setData(d); setError(null); } }).catch((e) => live && setError(String(e.message || e)));
    return () => { live = false; };
  }, [url, tick]);
  useEffect(() => {
    if (!opts.poll || !url) return;
    const h = setInterval(reload, opts.ms ?? 2500);
    return () => clearInterval(h);
  }, [opts.poll, opts.ms, url, reload]);
  return { data, error, reload, setData };
}

export const fmt = {
  score: (x: number | null | undefined) => (x === null || x === undefined || Number.isNaN(x) ? "–" : (x > 0 ? "+" : "") + x.toFixed(2)),
  pct: (x: number | null | undefined) => (x === null || x === undefined ? "–" : `${Math.round(x * 100)}%`),
  n: (x: number | null | undefined, d = 1) => (x === null || x === undefined ? "–" : x.toLocaleString(undefined, { maximumFractionDigits: d })),
  compact: (x: number | null | undefined) => (x === null || x === undefined ? "–" : Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 }).format(x)),
  ms: (x: number | null | undefined) => (x === null || x === undefined ? "–" : x < 1000 ? `${Math.round(x)} ms` : `${(x / 1000).toFixed(1)} s`),
  dur: (s: number | null | undefined) => (s === null || s === undefined ? "–" : s < 60 ? `${Math.round(s)}s` : s < 3600 ? `${Math.floor(s / 60)}m ${Math.round(s % 60)}s` : `${Math.floor(s / 3600)}h ${Math.round((s % 3600) / 60)}m`),
  when: (t: number | null | undefined) => (t ? new Date(t * 1000).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "–"),
};

/** Diverging fill for a score in [-1, 1]: red (harm) through gray (no help) to blue (helped). */
export function scoreFill(x: number | null | undefined): { background: string; color: string } {
  if (x === null || x === undefined || Number.isNaN(x)) return { background: "var(--surface-2)", color: "var(--muted)" };
  const m = Math.min(1, Math.abs(x));
  const pole = x >= 0 ? "var(--pos)" : "var(--neg)";
  return { background: `color-mix(in oklab, ${pole} ${Math.round(m * 85)}%, var(--mid))`, color: m > 0.55 ? "#fff" : "var(--ink)" };
}

export function Score({ x, big, title }: { x: number | null | undefined; big?: boolean; title?: string }) {
  return <span className={`score${big ? " big" : ""}`} style={scoreFill(x)} title={title}>{fmt.score(x)}</span>;
}

const STATUS: Record<string, [string, string]> = {
  done: ["var(--good)", "done"], played: ["var(--s7)", "played, awaiting judges"], running: ["var(--accent)", "running"], queued: ["var(--muted)", "queued"],
  error: ["var(--critical)", "error"], cancelled: ["var(--serious)", "cancelled"], interrupted: ["var(--warning)", "interrupted"],
  "done with errors": ["var(--serious)", "done with errors"],
};
export function Status({ s }: { s: string }) {
  const [c, label] = STATUS[s] || ["var(--muted)", s];
  return <span className="status"><i className="dot" style={{ background: c }} />{label}</span>;
}

export function Progress({ p }: { p: Record<string, number> }) {
  const total = p.total || 0;
  if (!total) return null;
  const seg = (k: string, c: string) => (p[k] ? <div key={k} style={{ width: `${(100 * p[k]) / total}%`, background: c }} title={`${p[k]} ${k}`} /> : null);
  return (
    <div className="progress" style={{ gap: 0 }}>
      {seg("done", "var(--good)")}{seg("played", "var(--s7)")}{seg("running", "var(--accent)")}{seg("error", "var(--critical)")}{seg("cancelled", "var(--serious)")}
    </div>
  );
}

export function Tabs<T extends string>({ tabs, on, set }: { tabs: [T, ReactNode][]; on: T; set: (t: T) => void }) {
  return <div className="tabs">{tabs.map(([k, l]) => <button key={k} className={on === k ? "on" : ""} onClick={() => set(k)}>{l}</button>)}</div>;
}

export function Tile({ label, value, hint }: { label: ReactNode; value: ReactNode; hint?: ReactNode }) {
  return <div className="tile"><div className="label">{label}</div><div className="value">{value}</div>{hint && <div className="hint">{hint}</div>}</div>;
}

export function Chip({ children, kind, title }: { children: ReactNode; kind?: "on" | "warn" | "bad" | "ok"; title?: string }) {
  return <span className={`chip ${kind || ""}`} title={title}>{children}</span>;
}

/** Hover tooltip that follows the pointer. */
export function useTooltip() {
  const [tip, setTip] = useState<{ x: number; y: number; content: ReactNode } | null>(null);
  const show = (e: React.MouseEvent, content: ReactNode) => setTip({ x: e.clientX + 12, y: e.clientY + 12, content });
  const hide = () => setTip(null);
  const node = tip ? <div className="tooltip" style={{ left: Math.min(tip.x, window.innerWidth - 330), top: tip.y }}>{tip.content}</div> : null;
  return { show, hide, node };
}

/** Width of an element, for responsive SVG charts. */
export function useWidth<T extends HTMLElement>(fallback = 600) {
  const ref = useRef<T>(null);
  const [w, setW] = useState(fallback);
  useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver((es) => setW(es[0].contentRect.width));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

export const SERIES = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)", "var(--s6)", "var(--s7)", "var(--s8)"];

export function label(id: string) {
  return id.replace(/^ollama:/, "").replace(/:latest$/, "");
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function ErrorBox({ error }: { error: string | null }) {
  return error ? <div className="errbox">{error}</div> : null;
}

/** Minimal Markdown for assistant replies: escapes everything, then bold, italics, inline code, headings and lists. */
export function Markdown({ text }: { text: string }) {
  const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const inline = (s: string) => esc(s)
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/(^|[^*])\*(?!\s)([^*]+?)\*(?!\*)/g, "$1<i>$2</i>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
  const out: string[] = [];
  let list: "ul" | "ol" | null = null;
  const close = () => { if (list) { out.push(`</${list}>`); list = null; } };
  for (const line of text.split("\n")) {
    const ul = line.match(/^\s*[-*•]\s+(.*)$/), ol = line.match(/^\s*\d+[.)]\s+(.*)$/), h = line.match(/^\s*#{1,6}\s+(.*)$/);
    if (ul || ol) {
      const kind = ul ? "ul" : "ol";
      if (list !== kind) { close(); out.push(`<${kind}>`); list = kind; }
      out.push(`<li>${inline((ul || ol)![1])}</li>`);
    } else {
      close();
      if (h) out.push(`<div class="md-h">${inline(h[1])}</div>`);
      else if (line.trim()) out.push(`<p>${inline(line)}</p>`);
    }
  }
  close();
  return <div className="md" dangerouslySetInnerHTML={{ __html: out.join("") }} />;
}
