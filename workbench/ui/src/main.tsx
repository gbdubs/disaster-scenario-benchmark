import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import "./styles.css";
import { fmt, useData } from "./lib";
import Overview from "./pages/Overview";
import Runs from "./pages/Runs";
import NewRun from "./pages/NewRun";
import RunDetail from "./pages/RunDetail";
import Conversation from "./pages/Conversation";
import Cases from "./pages/Cases";
import CaseDetail from "./pages/CaseDetail";
import Compare from "./pages/Compare";
import Models from "./pages/Models";
import Calibration, { CalibrationTask } from "./pages/Calibration";
import HowItWorks from "./pages/HowItWorks";

function Layout({ children }: { children: React.ReactNode }) {
  const { data: st } = useData("/api/status", { poll: true, ms: 5000 });
  const jobs = st ? Object.keys(st.jobs).length : 0;
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand"><b>DSB Workbench</b><span>Disaster Scenario Benchmark</span></div>
        <nav className="nav">
          <NavLink to="/" end>Overview</NavLink>
          <NavLink to="/how">How it works</NavLink>
          <div className="sep" />
          <NavLink to="/runs" end>Runs</NavLink>
          <NavLink to="/runs/new">New run</NavLink>
          <NavLink to="/compare">Compare systems</NavLink>
          <div className="sep" />
          <NavLink to="/cases">Cases</NavLink>
          <NavLink to="/models">Models &amp; systems</NavLink>
          <NavLink to="/calibration">Calibration</NavLink>
        </nav>
        <div className="foot">
          {st && <>
            <span>{jobs ? <><i className="dot" style={{ background: "var(--accent)" }} /> {jobs} job{jobs > 1 ? "s" : ""} running</> : "idle"}</span>
            {st.counts.approvals_pending > 0 && <a href="/runs" style={{ color: "var(--serious)" }}>{st.counts.approvals_pending} batch wave{st.counts.approvals_pending > 1 ? "s" : ""} waiting for approval</a>}
            <span>batch spend ${(st.counts.batch_spend || 0).toFixed(2)}</span>
            <span>{st.ollama.length} local models</span>
            <span>{fmt.n(st.cases.runnable, 0)} runnable cases</span>
            <span title="cases data version / prompt versions">data {st.versions.cases_data} · prompts {st.versions.harness_prompts}</span>
          </>}
        </div>
      </aside>
      <main className="main">{children}</main>
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/how" element={<HowItWorks />} />
          <Route path="/runs" element={<Runs />} />
          <Route path="/runs/new" element={<NewRun />} />
          <Route path="/runs/:id" element={<RunDetail />} />
          <Route path="/conversations/:id" element={<Conversation />} />
          <Route path="/cases" element={<Cases />} />
          <Route path="/cases/:id" element={<CaseDetail />} />
          <Route path="/compare" element={<Compare />} />
          <Route path="/models" element={<Models />} />
          <Route path="/calibration" element={<Calibration />} />
          <Route path="/calibration/:id" element={<CalibrationTask />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  </React.StrictMode>,
);
