import { useState } from "react";
import { api } from "../api";
import { Chip, ErrorBox, fmt, useData } from "../lib";

const BLANK_EP = { id: "", label: "", provider: "ollama", model: "", base_url: "", options: '{"temperature": 0.3, "num_ctx": 16384}', api_key_env: "", max_concurrency: 4, notes: "" };

export default function Models() {
  const { data: eps, reload } = useData<any[]>("/api/endpoints", { poll: true, ms: 10000 });
  const { data: systems, reload: reloadS } = useData<any[]>("/api/systems");
  const { data: pr } = useData<any>("/api/prompts");
  const [ep, setEp] = useState<any | null>(null);
  const [sys, setSys] = useState<any | null>(null);
  const [test, setTest] = useState<Record<string, any>>({});
  const [err, setErr] = useState<string | null>(null);

  const saveEp = async () => {
    setErr(null);
    try {
      await api.post("/api/endpoints", { ...ep, options: JSON.parse(ep.options || "{}"), max_concurrency: +ep.max_concurrency, base_url: ep.base_url || null, api_key_env: ep.api_key_env || null });
      setEp(null); reload();
    } catch (e: any) { setErr(e.message); }
  };
  const saveSys = async () => {
    setErr(null);
    try { await api.post("/api/systems", sys); setSys(null); reloadS(); } catch (e: any) { setErr(e.message); }
  };
  const runTest = async (id: string) => { setTest({ ...test, [id]: { busy: true } }); const r = await api.post("/api/endpoints/test", { id }); setTest((t) => ({ ...t, [id]: r })); };

  return (
    <div>
      <div className="page-head">
        <div><h1>Models &amp; systems</h1><div className="sub"><b>Endpoints</b> are models you can call; any of them can play any role. A <b>system</b> is something under test: an endpoint plus how it is prompted, optionally with its answers rewritten (used to validate the harness).</div></div>
        <div className="row">
          <button onClick={() => api.post("/api/endpoints/import-ollama").then(reload)}>Import local Ollama models</button>
          <button className="primary" onClick={() => setEp({ ...BLANK_EP })}>Add endpoint</button>
        </div>
      </div>
      <ErrorBox error={err} />
      {ep && (
        <div className="card mb16">
          <h2>Endpoint</h2>
          <div className="grid3 mt8">
            <label className="field">Id (unique)<input value={ep.id} onChange={(e) => setEp({ ...ep, id: e.target.value })} placeholder="ollama:qwen3:8b:judge" /></label>
            <label className="field">Label<input value={ep.label} onChange={(e) => setEp({ ...ep, label: e.target.value })} /></label>
            <label className="field">Provider
              <select value={ep.provider} onChange={(e) => setEp({ ...ep, provider: e.target.value })}>
                <option value="ollama">ollama (local)</option><option value="openai">OpenAI-compatible (llama.cpp, LM Studio, vLLM, hosted)</option><option value="anthropic">Anthropic API</option><option value="claude_cli">claude CLI</option><option value="codex_cli">codex CLI (OpenAI, signed-in account)</option><option value="agy_cli">agy CLI (Google Antigravity: Gemini)</option>
              </select>
            </label>
            <label className="field">Model<input value={ep.model} onChange={(e) => setEp({ ...ep, model: e.target.value })} placeholder="qwen3:8b" /></label>
            <label className="field">Base URL<input value={ep.base_url || ""} onChange={(e) => setEp({ ...ep, base_url: e.target.value })} placeholder="default for the provider" /></label>
            <label className="field">API key environment variable<input value={ep.api_key_env || ""} onChange={(e) => setEp({ ...ep, api_key_env: e.target.value })} placeholder="e.g. ANTHROPIC_API_KEY" /></label>
            <label className="field">Options (JSON; for ollama: temperature, num_ctx, think)<input className="mono" value={ep.options} onChange={(e) => setEp({ ...ep, options: e.target.value })} /></label>
            <label className="field">Max concurrent calls<input type="number" value={ep.max_concurrency} onChange={(e) => setEp({ ...ep, max_concurrency: e.target.value })} /></label>
            <label className="field">Notes<input value={ep.notes || ""} onChange={(e) => setEp({ ...ep, notes: e.target.value })} /></label>
          </div>
          <div className="row mt16"><button className="primary" onClick={saveEp}>Save</button><button onClick={() => setEp(null)}>Cancel</button></div>
        </div>
      )}
      <div className="card flush mb16">
        <div className="card-head"><h2>Endpoints</h2></div>
        <table>
          <thead><tr><th>Endpoint</th><th>Provider · model</th><th>Options</th><th className="num">Calls</th><th className="num">Mean latency</th><th className="num">Tokens in / out</th><th className="num">Errors</th><th /></tr></thead>
          <tbody>{(eps || []).map((e) => (
            <tr key={e.id}>
              <td><b>{e.label}</b><div className="tiny muted mono">{e.id}</div>{e.notes && <div className="tiny muted">{e.notes}</div>}
                {test[e.id] && <div className="small mt8">{test[e.id].busy ? "testing…" : test[e.id].ok ? <span style={{ color: "var(--good-ink)" }}>✓ {fmt.ms(test[e.id].latency_ms)}: “{test[e.id].text.slice(0, 80)}”</span> : <span style={{ color: "var(--critical)" }}>✗ {test[e.id].error}</span>}</div>}
              </td>
              <td className="small">{e.provider} · <span className="mono">{e.model}</span>{e.base_url && <div className="tiny muted">{e.base_url}</div>}</td>
              <td className="mono tiny">{JSON.stringify(e.options)}</td>
              <td className="num">{fmt.n(e.usage?.calls, 0)}</td><td className="num">{fmt.ms(e.usage?.latency_ms)}</td>
              <td className="num small">{fmt.compact(e.usage?.tokens_in)} / {fmt.compact(e.usage?.tokens_out)}</td><td className="num">{e.usage?.errors || ""}</td>
              <td className="nowrap"><button className="small" onClick={() => runTest(e.id)}>Test</button> <button className="small" onClick={() => setEp({ ...e, options: JSON.stringify(e.options) })}>Edit</button> <button className="small ghost" onClick={() => setEp({ ...e, id: e.id + ":copy", label: e.label + " (copy)", options: JSON.stringify(e.options) })}>Copy</button></td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <div className="card flush">
        <div className="card-head"><h2>Systems under test</h2><button className="primary small" onClick={() => setSys({ id: "", label: "", endpoint_id: eps?.[0]?.id || "", profile: "careful", system_prompt: "", transform: "", transform_endpoint_id: "", notes: "" })}>Add system</button></div>
        {sys && (
          <div style={{ padding: 16 }}>
            <div className="grid3">
              <label className="field">Id<input value={sys.id} onChange={(e) => setSys({ ...sys, id: e.target.value })} placeholder="qwen3:8b/careful" /></label>
              <label className="field">Label<input value={sys.label} onChange={(e) => setSys({ ...sys, label: e.target.value })} /></label>
              <label className="field">Endpoint<select value={sys.endpoint_id} onChange={(e) => setSys({ ...sys, endpoint_id: e.target.value })}>{(eps || []).map((e) => <option key={e.id} value={e.id}>{e.label}</option>)}</select></label>
              <label className="field">Instructions<select value={sys.profile} onChange={(e) => setSys({ ...sys, profile: e.target.value, system_prompt: e.target.value === "custom" ? sys.system_prompt : "" })}>
                {Object.keys(pr?.sut_profiles || {}).map((p) => <option key={p}>{p}</option>)}<option value="custom">custom</option></select></label>
              <label className="field">Rewrite answers (harness validation)<select value={sys.transform || ""} onChange={(e) => setSys({ ...sys, transform: e.target.value })}><option value="">no rewrite</option>{Object.keys(pr?.transforms || {}).map((t) => <option key={t}>{t}</option>)}</select></label>
              {sys.transform && <label className="field">Rewrite model<select value={sys.transform_endpoint_id} onChange={(e) => setSys({ ...sys, transform_endpoint_id: e.target.value })}><option value="">choose…</option>{(eps || []).map((e) => <option key={e.id} value={e.id}>{e.label}</option>)}</select></label>}
            </div>
            <label className="field mt8">System prompt{sys.profile !== "custom" && <span className="muted"> (from the "{sys.profile}" profile)</span>}
              <textarea rows={4} value={sys.profile === "custom" ? sys.system_prompt : pr?.sut_profiles?.[sys.profile] || ""} disabled={sys.profile !== "custom"} onChange={(e) => setSys({ ...sys, system_prompt: e.target.value })} />
            </label>
            {sys.transform && <div className="explain mt8">{pr?.transforms?.[sys.transform]}</div>}
            <div className="row mt16"><button className="primary" onClick={saveSys}>Save</button><button onClick={() => setSys(null)}>Cancel</button></div>
          </div>
        )}
        <table>
          <thead><tr><th>System</th><th>Endpoint</th><th>Instructions</th><th>Answer rewrite</th><th /></tr></thead>
          <tbody>{(systems || []).map((s) => (
            <tr key={s.id}>
              <td><b>{s.label}</b><div className="tiny muted mono">{s.id}</div>{s.notes && <div className="tiny muted">{s.notes}</div>}</td>
              <td className="small">{s.endpoint_id}</td>
              <td><Chip>{s.profile}</Chip><div className="tiny muted mt8" style={{ maxWidth: 420 }}>{s.system_prompt.slice(0, 140)}…</div></td>
              <td>{s.transform ? <><Chip kind="warn">{s.transform}</Chip><div className="tiny muted">by {s.transform_endpoint_id}</div></> : <span className="muted small">none</span>}</td>
              <td className="nowrap"><button className="small" onClick={() => setSys({ ...s, transform: s.transform || "", transform_endpoint_id: s.transform_endpoint_id || "" })}>Edit</button> <button className="small ghost" onClick={() => api.del(`/api/systems/${encodeURIComponent(s.id)}`).then(reloadS)}>Delete</button></td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </div>
  );
}
