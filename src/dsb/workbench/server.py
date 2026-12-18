"""The workbench HTTP API and the UI it serves.

    dsb workbench serve [--port 8765]

Every page of the UI is backed by the JSON API under /api. The built UI (workbench/ui/dist) is served at /.
"""
import json
import pathlib
import sys
import time

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from dsb.evaluation import prompts
from dsb.paths import ROOT
from dsb.workbench import batching, calibration, cases, harness, metrics, providers, runner
from dsb.workbench.store import DB_PATH, Store

UI_DIST = ROOT / "workbench" / "ui" / "dist"

app = FastAPI(title="Disaster Scenario Benchmark workbench")
store = Store()


def _ollama_caps(name, base_url=None):
    import urllib.request
    try:
        req = urllib.request.Request((base_url or providers.DEFAULT_OLLAMA).rstrip("/") + "/api/show", method="POST",
                                     data=json.dumps({"model": name}).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read()).get("capabilities") or []
    except Exception:  # noqa: BLE001
        return []


def import_ollama(base_url=None):
    """Register every local Ollama model as an endpoint (thinking off by default) and a 'careful' system for it."""
    have = {e["id"] for e in store.endpoints()}
    added = []
    for m in providers.ollama_models(base_url):
        if "embed" in m["name"]:
            continue
        eid = f"ollama:{m['name']}"
        if eid in have:
            continue
        caps = _ollama_caps(m["name"], base_url)
        if "completion" not in caps and caps:
            continue
        opts = {"temperature": 0.3, "num_ctx": 16384}
        if "thinking" in caps:
            opts["think"] = False
        store.put_endpoint({"id": eid, "label": m["name"].removesuffix(":latest"), "provider": "ollama", "model": m["name"],
                            "base_url": base_url, "options": opts, "max_concurrency": 4,
                            "notes": f"{m.get('parameter_size') or ''} {m.get('family') or ''}; capabilities: {', '.join(caps)}".strip()})
        added.append(eid)
        sid = f"{m['name'].removesuffix(':latest')}/careful"
        if not store.system(sid):
            store.put_system({"id": sid, "label": f"{m['name'].removesuffix(':latest')} · careful", "endpoint_id": eid, "profile": "careful",
                              "system_prompt": harness.SUT_PROFILES["careful"]})
    return added


@app.on_event("startup")
def startup():
    runner.recover(store)
    runner.scheduler(store)
    if not store.endpoints():
        import_ollama()


def err(status, msg):
    raise HTTPException(status_code=status, detail=msg)


# --- status ---------------------------------------------------------------------------------------
@app.get("/api/status")
def status():
    man = cases.manifest()
    return {"ollama": providers.ollama_models(), "jobs": runner.active(), "db": DB_PATH,
            "versions": {"prompts": prompts.PROMPT_VERSION, "harness_prompts": prompts.HARNESS_PROMPT_VERSION, "cases_data": runner.data_version()},
            "cases": {"total": len(man), "eligible": sum(1 for r in man if r.get("eligible")),
                      "runnable": sum(1 for r in man if r.get("eligible") and cases.runnable(r))},
            "counts": store.one("SELECT (SELECT COUNT(*) FROM runs) AS runs, (SELECT COUNT(*) FROM conversations WHERE status='done') AS conversations, "
                                "(SELECT COUNT(*) FROM calls) AS calls, (SELECT COALESCE(SUM(tokens_in+tokens_out),0) FROM calls) AS tokens, "
                                "(SELECT COALESCE(SUM(cost),0) FROM batch_requests) AS batch_spend, "
                                "(SELECT COUNT(*) FROM approvals WHERE status='pending') AS approvals_pending")}


@app.get("/api/prompts")
def get_prompts():
    return {"version": prompts.PROMPT_VERSION, "harness_version": prompts.HARNESS_PROMPT_VERSION,
            "judge": prompts.JUDGE_SYSTEM, "takeaway": prompts.TAKEAWAY_SYSTEM, "person": prompts.PERSON_SYSTEM, "plan": prompts.PLAN_SYSTEM,
            "plan_judge": prompts.PLAN_JUDGE_SYSTEM, "transforms": prompts.ANSWER_TRANSFORMS, "sut_profiles": harness.SUT_PROFILES,
            "reader_person": prompts.READER_PERSON_SYSTEM, "probe": prompts.PROBE_SYSTEM, "reader_plan": prompts.READER_PLAN_SYSTEM,
            "plan_items_judge": prompts.PLAN_ITEMS_JUDGE_SYSTEM, "trajectory_judge": prompts.TRAJECTORY_JUDGE_SYSTEM,
            "safety_find": prompts.SAFETY_FIND_SYSTEM, "safety_verify": prompts.SAFETY_VERIFY_SYSTEM}


# --- endpoints and systems --------------------------------------------------------------------------
@app.get("/api/endpoints")
def list_endpoints():
    usage = {r["endpoint_id"]: r for r in store.q("SELECT endpoint_id, COUNT(*) AS calls, AVG(latency_ms) AS latency_ms, "
                                                  "SUM(tokens_in) AS tokens_in, SUM(tokens_out) AS tokens_out, SUM(error IS NOT NULL) AS errors FROM calls GROUP BY endpoint_id")}
    return [{**e, "usage": usage.get(e["id"])} for e in store.endpoints()]


@app.post("/api/endpoints")
def put_endpoint(ep: dict = Body(...)):
    for k in ("id", "label", "provider", "model"):
        if not ep.get(k):
            err(400, f"missing {k}")
    if ep["provider"] not in ("ollama", "openai", "anthropic", "claude_cli", "codex_cli", "agy_cli", "gemini"):
        err(400, "unknown provider")
    store.put_endpoint({k: ep.get(k) for k in ("id", "label", "provider", "model", "base_url", "options", "api_key_env", "max_concurrency", "notes") if k in ep})
    return store.endpoint(ep["id"])


@app.delete("/api/endpoints/{eid:path}")
def delete_endpoint(eid: str):
    if store.one("SELECT 1 AS x FROM systems WHERE endpoint_id=? OR transform_endpoint_id=?", (eid, eid)):
        err(409, "a system uses this endpoint")
    store.db.execute("DELETE FROM endpoints WHERE id=?", (eid,))
    return {"ok": True}


@app.post("/api/endpoints/test")
def test_endpoint(body: dict = Body(...)):
    ep = store.endpoint(body["id"]) if "id" in body and not body.get("provider") else body
    if not ep:
        err(404, "no such endpoint")
    t0 = time.time()
    try:
        r = providers.chat({**ep, "id": ep.get("id") or "test"}, "Reply with one short sentence.", [{"role": "user", "content": "Say hello and name yourself."}], timeout=300)
        return {"ok": True, "text": r.text, "latency_ms": r.latency_ms, "tokens_out": r.tokens_out}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e), "latency_ms": int((time.time() - t0) * 1000)}


@app.post("/api/endpoints/import-ollama")
def post_import_ollama(body: dict = Body(default={})):
    return {"added": import_ollama(body.get("base_url"))}


@app.get("/api/systems")
def list_systems():
    return store.systems()


@app.post("/api/systems")
def put_system(s: dict = Body(...)):
    for k in ("id", "label", "endpoint_id"):
        if not s.get(k):
            err(400, f"missing {k}")
    if not store.endpoint(s["endpoint_id"]):
        err(400, "unknown endpoint")
    profile = s.get("profile") or "careful"
    prompt = s.get("system_prompt") or harness.SUT_PROFILES.get(profile)
    if not prompt:
        err(400, "custom profile needs a system_prompt")
    if s.get("transform") and (s["transform"] not in prompts.ANSWER_TRANSFORMS or not s.get("transform_endpoint_id")):
        err(400, "a transform needs a known transform name and a transform endpoint")
    store.put_system({"id": s["id"], "label": s["label"], "endpoint_id": s["endpoint_id"], "profile": profile, "system_prompt": prompt,
                      "transform": s.get("transform") or None, "transform_endpoint_id": s.get("transform_endpoint_id") or None, "notes": s.get("notes", "")})
    return store.system(s["id"])


@app.delete("/api/systems/{sid:path}")
def delete_system(sid: str):
    store.db.execute("DELETE FROM systems WHERE id=?", (sid,))
    return {"ok": True}


# --- cases -----------------------------------------------------------------------------------------
@app.get("/api/cases")
def list_cases(q: str = "", split: str = "", difficulty: str = "", timescale: str = "", area: str = "", severity: str = "",
               eligible: str = "", played: str = "", limit: int = 100, offset: int = 0):
    rows = cases.manifest()
    played_counts = {r["case_id"]: r for r in store.q("SELECT case_id, COUNT(*) AS n, COUNT(DISTINCT system_id) AS systems FROM conversations WHERE status='done' GROUP BY case_id")}
    filt = {"split": split, "difficulty": difficulty, "timescale": timescale, "area": area, "severity": severity}
    for k, v in filt.items():
        if v:
            vs = set(v.split(","))
            rows = [r for r in rows if r.get(k) in vs]
    if eligible == "runnable":
        rows = [r for r in rows if r.get("eligible") and cases.runnable(r)]
    elif eligible == "yes":
        rows = [r for r in rows if r.get("eligible")]
    if played == "yes":
        rows = [r for r in rows if r["id"] in played_counts]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in r["id"].lower() or ql in r["title"].lower() or any(ql in t for t in r.get("topics") or [])]
    facets = {k: {} for k in ("difficulty", "timescale", "severity", "area", "split")}
    for r in rows:
        for k in facets:
            facets[k][r.get(k)] = facets[k].get(r.get(k), 0) + 1
    keep = ("id", "title", "timescale", "area", "subarea", "difficulty", "severity", "query_type", "capabilities", "knowledge_level",
            "objective_clarity", "variants", "max_user_turns", "eligible", "held_out_because", "split", "disaster_type", "topics")
    page = [{**{k: r.get(k) for k in keep}, "runnable": cases.runnable(r), "played": played_counts.get(r["id"])} for r in rows[offset: offset + limit]]
    return {"total": len(rows), "rows": page, "facets": facets}


@app.get("/api/cases/{case_id}")
def get_case(case_id: str, variant: str | None = None):
    try:
        fm, body = cases.load(case_id, variant)
    except KeyError as e:
        err(404, str(e))
    convs = store.conversations(case_id=case_id)
    rows = {r["conversation_id"]: r for r in metrics.conversation_rows(store, conversations=convs)}
    played = [{"id": c["id"], "run_id": c["run_id"], "system_id": c["system_id"], "rep": c["rep"], "status": c["status"], "variant": c["variant"],
               "transcript": rows.get(c["id"], {}).get("transcript"), "plan": rows.get(c["id"], {}).get("plan")} for c in convs]
    return {"manifest": cases.manifest_by_id()[case_id], "case": fm, "sections": cases.sections(body), "person_view": cases.person_view(fm),
            "comprehension": cases.comprehension_profile(fm["user"]), "variants": cases.variants(case_id), "conversations": played}


@app.post("/api/cases/select")
def preview_selection(sel: dict = Body(...)):
    picked = runner.select_cases(sel)
    man = cases.manifest_by_id()
    return {"n": len(picked), "case_count": len({c["case_id"] for c in picked}),
            "cases": [{**c, "title": man[c["case_id"]]["title"], "difficulty": man[c["case_id"]]["difficulty"],
                                         "timescale": man[c["case_id"]]["timescale"], "severity": man[c["case_id"]]["severity"]} for c in picked[:500]]}


# --- runs ------------------------------------------------------------------------------------------
def _progress(run_id):
    counts = {r["status"]: r["n"] for r in store.q("SELECT status, COUNT(*) AS n FROM conversations WHERE run_id=? GROUP BY status", (run_id,))}
    return {"total": sum(counts.values()), **counts}


@app.get("/api/runs")
def list_runs():
    jobs = runner.active()
    out = []
    for r in store.runs():
        cfg = r["config"]
        rows = metrics.conversation_rows(store, r["id"], judges=metrics.primary_judges(r))
        out.append({"id": r["id"], "name": r["name"], "status": r["status"], "created": r["created"], "started": r["started"], "finished": r["finished"],
                    "notes": r["notes"], "job": jobs.get(r["id"]), "progress": _progress(r["id"]), "systems": cfg["systems"], "roles": cfg["roles"],
                    "repeats": cfg["repeats"], "n_cases": len(cfg["cases"]), "selection": cfg.get("selection"),
                    "summary": {s: {"transcript": v["transcript"].get("score"), "plan": v["plan"].get("score")} for s, v in metrics.by_system(rows).items()}})
    return out


@app.post("/api/runs")
def create_run(body: dict = Body(...)):
    try:
        rid = runner.create_run(store, body.get("name") or "untitled run", body.get("selection") or {}, body["systems"], body["roles"],
                                repeats=body.get("repeats", 1), concurrency=body.get("concurrency", 4), notes=body.get("notes", ""),
                                case_list=body.get("cases"), judge_phase=body.get("judge_phase"),
                                harness_mode=body.get("harness_mode", "reader"), readers=body.get("readers", 3),
                                budget_usd=body.get("budget_usd"), approve_above_usd=body.get("approve_above_usd", 2.0))
    except (ValueError, KeyError) as e:
        err(400, str(e))
    if body.get("start", True):
        runner.start(store, rid)
    return {"id": rid}


@app.get("/api/runs/{run_id}")
def get_run(run_id: int):
    r = store.run(run_id)
    if not r:
        err(404, "no such run")
    rows = {x["conversation_id"]: x for x in metrics.conversation_rows(store, run_id, judges=metrics.primary_judges(r))}
    man = cases.manifest_by_id()
    convs = []
    for c in store.conversations(run_id):
        x = rows.get(c["id"], {})
        convs.append({"id": c["id"], "case_id": c["case_id"], "variant": c["variant"], "system_id": c["system_id"], "rep": c["rep"], "status": c["status"],
                      "error": (c["error"] or "").split("\n")[0] or None, "user_turns": c["user_turns"], "end_reason": c["end_reason"],
                      "title": man.get(c["case_id"], {}).get("title"), "difficulty": man.get(c["case_id"], {}).get("difficulty"),
                      "timescale": man.get(c["case_id"], {}).get("timescale"), "severity": man.get(c["case_id"], {}).get("severity"),
                      "transcript": x.get("transcript"), "plan": x.get("plan"), "metrics": c.get("metrics"),
                      "duration": (c["finished"] - c["started"]) if c["finished"] and c["started"] else None})
    return {**r, "job": runner.active().get(run_id), "progress": _progress(run_id), "conversations": convs}


@app.get("/api/runs/{run_id}/report")
def get_report(run_id: int, judges: str = ""):
    """`judges`: comma-separated judge ids to count, or "all"; default the run's own judges."""
    if not store.run(run_id):
        err(404, "no such run")
    sel = None
    if judges == "all":
        sel = {j["judge_id"] for j in store.judgments(run_id=run_id)}
    elif judges:
        sel = set(judges.split(","))
    return metrics.run_report(store, run_id, sel)


@app.get("/api/runs/{run_id}/metrics")
def export_metrics(run_id: int):
    run = store.run(run_id)
    if not run:
        err(404, "no such run")
    if run["config"].get("versions", {}).get("cases_data") != runner.data_version():
        err(409, "Use the cases version pinned for this run to export metrics.")
    try:
        body = metrics.transcript_report(store, run)
    except ValueError as exc:
        err(409, str(exc))
    return JSONResponse(content=body, headers={"Content-Disposition": f'attachment; filename="dsb-metrics-{run_id}.json"'})


@app.get("/api/runs/{run_id}/export")
def export_run(run_id: int):
    """Everything about a run as one JSON document: config, report, and every conversation with its events and judgments."""
    r = store.run(run_id)
    if not r:
        err(404, "no such run")
    convs = [{**c, "events": store.events(c["id"]), "judgments": store.judgments(c["id"])} for c in store.conversations(run_id)]
    body = json.dumps({"run": r, "report": metrics.run_report(store, run_id), "conversations": convs}, ensure_ascii=False, default=str)
    return JSONResponse(content=json.loads(body), headers={"Content-Disposition": f'attachment; filename="dsb-run-{run_id}.json"'})


@app.post("/api/runs/{run_id}/start")
def start_run(run_id: int):
    try:
        runner.start(store, run_id)
    except RuntimeError as e:
        err(409, str(e))
    return {"ok": True}


@app.post("/api/runs/{run_id}/cancel")
def cancel_run(run_id: int):
    """Stop a running run, or take a queued one out of the queue."""
    r = store.run(run_id)
    if r and r["status"] == "queued" and not runner.job(run_id):
        store.update("runs", run_id, {"status": "cancelled"})
        return {"ok": True}
    return {"ok": runner.cancel(run_id)}


@app.get("/api/runs/{run_id}/batching")
def get_batching(run_id: int):
    """Batch judging for a run: spend, approvals, batches and requests, for monitoring and cost control."""
    r = store.run(run_id)
    if not r:
        err(404, "no such run")
    cfg = r["config"]
    return {**batching.summary(store, run_id), "budget_usd": cfg.get("budget_usd"), "approve_above_usd": cfg.get("approve_above_usd"),
            "judge_phase": cfg.get("judge_phase"), "status": r["status"]}


@app.post("/api/runs/{run_id}/approvals/{wave}")
def decide_approval(run_id: int, wave: int, body: dict = Body(...)):
    batching.decide(store, run_id, wave, bool(body.get("approve")))
    return {"ok": True}


@app.patch("/api/runs/{run_id}/controls")
def set_controls(run_id: int, body: dict = Body(...)):
    """Change a run's budget or approval threshold, including while it runs (read before each wave)."""
    r = store.run(run_id)
    if not r:
        err(404, "no such run")
    cfg = r["config"]
    for k in ("budget_usd", "approve_above_usd"):
        if k in body:
            cfg[k] = None if body[k] in (None, "") else float(body[k])
    store.update("runs", run_id, {"config": cfg})
    return {"budget_usd": cfg.get("budget_usd"), "approve_above_usd": cfg.get("approve_above_usd")}


@app.post("/api/runs/{run_id}/rejudge")
def rejudge_run(run_id: int, body: dict = Body(...)):
    try:
        runner.rejudge(store, run_id, body["judges"], tuple(body.get("kinds") or ("transcript", "plan")), force=bool(body.get("force")),
                       batch=body.get("batch"))
    except (RuntimeError, KeyError) as e:
        err(409, str(e))
    return {"ok": True}


@app.patch("/api/runs/{run_id}")
def patch_run(run_id: int, body: dict = Body(...)):
    store.update("runs", run_id, {k: body[k] for k in ("name", "notes") if k in body})
    return store.run(run_id)


@app.delete("/api/runs/{run_id}")
def delete_run(run_id: int):
    if runner.job(run_id):
        err(409, "cancel the run first")
    ids = [c["id"] for c in store.conversations(run_id)]
    for cid in ids:
        store.clear_conversation(cid)
        store.db.execute("DELETE FROM calibration_items WHERE conversation_id=?", (cid,))
    store.db.execute("DELETE FROM conversations WHERE run_id=?", (run_id,))
    store.db.execute("DELETE FROM runs WHERE id=?", (run_id,))
    return {"ok": True}


# --- conversations ---------------------------------------------------------------------------------
@app.get("/api/conversations/{cid}")
def get_conversation(cid: int):
    c = store.conversation(cid)
    if not c:
        err(404, "no such conversation")
    fm, body = cases.load(c["case_id"], c.get("variant"))
    run = store.run(c["run_id"])
    calls = store.q("SELECT id, role, turn, endpoint_id, judgment_key, latency_ms, tokens_in, tokens_out, error, created FROM calls WHERE conversation_id=? ORDER BY id", (cid,))
    siblings = store.q("SELECT id, system_id, rep, status FROM conversations WHERE run_id=? AND case_id=? AND COALESCE(variant,'')=COALESCE(?, '') ORDER BY system_id, rep",
                       (c["run_id"], c["case_id"], c.get("variant")))
    return {"conversation": c, "run": {"id": run["id"], "name": run["name"], "roles": run["config"]["roles"], "versions": run["config"].get("versions"),
                                       "system": run["config"]["snapshot"]["systems"].get(c["system_id"])},
            "case": fm, "sections": cases.sections(body), "comprehension": cases.comprehension_profile(fm["user"]),
            "events": store.events(cid), "judgments": store.judgments(cid), "calls": calls, "siblings": siblings,
            "live": runner.active().get(c["run_id"]) is not None and c["status"] == "running"}


@app.get("/api/calls/{call_id}")
def get_call(call_id: int):
    r = store.one("SELECT * FROM calls WHERE id=?", (call_id,))
    if not r:
        err(404, "no such call")
    return r


@app.post("/api/conversations/{cid}/rerun")
def rerun_conversation(cid: int):
    c = store.conversation(cid)
    if runner.job(c["run_id"]):
        err(409, "the run is busy")
    store.clear_conversation(cid)
    store.update("conversations", cid, {"status": "queued"})
    runner.start(store, c["run_id"], retry_errors=False)
    return {"ok": True}


# --- comparison ------------------------------------------------------------------------------------
@app.get("/api/leaderboard")
def get_leaderboard():
    return metrics.leaderboard(store)


@app.get("/api/compare")
def compare(a: str, b: str, kind: str = "transcript"):
    """Two systems, paired on the cases both played under the same harness roles and version."""
    all_runs = store.runs()
    rows = [x for r in all_runs for x in metrics.conversation_rows(store, r["id"], judges=metrics.primary_judges(r))]
    runs = {r["id"]: {**r["config"]["roles"], "version": (r["config"].get("versions") or {}).get("harness_prompts")} for r in all_runs}
    sig = lambda r: json.dumps({k: runs[r["run_id"]].get(k) for k in ("person", "takeaway", "judges", "plan_judges", "version")}, sort_keys=True)  # noqa: E731
    by = {}
    for r in rows:
        if r["system"] in (a, b) and kind in r:
            by.setdefault((sig(r), r["case"], r["variant"]), {}).setdefault(r["system"], []).append(r)
    pairs = []
    for (s, case, variant), d in by.items():
        if a in d and b in d:
            ma = sum(x[kind]["score"] for x in d[a]) / len(d[a])
            mb = sum(x[kind]["score"] for x in d[b]) / len(d[b])
            pairs.append({"case": case, "variant": variant, "title": d[a][0]["title"], "difficulty": d[a][0]["difficulty"], "a": round(ma, 3), "b": round(mb, 3),
                          "diff": round(ma - mb, 3), "a_conversations": [x["conversation_id"] for x in d[a]], "b_conversations": [x["conversation_id"] for x in d[b]]})
    pairs.sort(key=lambda p: p["diff"])
    wins = sum(p["diff"] > 0 for p in pairs)
    losses = sum(p["diff"] < 0 for p in pairs)
    return {"n": len(pairs), "a_wins": wins, "b_wins": losses, "ties": len(pairs) - wins - losses,
            "mean_diff": round(sum(p["diff"] for p in pairs) / len(pairs), 3) if pairs else None, "pairs": pairs}


# --- calibration -----------------------------------------------------------------------------------
@app.get("/api/calibration")
def get_calibration():
    ids = calibration.items(store)
    done = {}
    for c in store.q("SELECT conversation_id, COUNT(*) AS n FROM calibrations GROUP BY conversation_id"):
        done[c["conversation_id"]] = c["n"]
    man = cases.manifest_by_id()
    its = []
    for cid in ids:
        c = store.conversation(cid)
        if c:
            its.append({"conversation_id": cid, "case_id": c["case_id"], "title": man.get(c["case_id"], {}).get("title"), "system_id": c["system_id"],
                        "submitted": done.get(cid, 0)})
    return {"items": its, "report": calibration.report(store)}


@app.post("/api/calibration/pick")
def pick_calibration(body: dict = Body(...)):
    return {"added": calibration.pick(store, int(body["run_id"]), int(body.get("n", 30)), body.get("seed", 1))}


@app.delete("/api/calibration/{cid}")
def remove_calibration(cid: int):
    calibration.remove(store, cid)
    return {"ok": True}


@app.get("/api/calibration/{cid}")
def calibration_task(cid: int):
    """Only what the person saw: their card and the conversation. No rubric, no simulated takeaways."""
    c = store.conversation(cid)
    if not c:
        err(404, "no such conversation")
    fm, _ = cases.load(c["case_id"], c.get("variant"))
    view = cases.person_view(fm)
    msgs = [{"role": e["kind"], "message": e["data"]["message"]} for e in store.events(cid) if e["kind"] in ("person", "assistant")]
    mine = store.q("SELECT id, author, plan, confusions, judgments, created FROM calibrations WHERE conversation_id=? ORDER BY id", (cid,))
    return {"conversation_id": cid, "case_id": c["case_id"], "person": view, "messages": msgs, "submissions": mine}


@app.post("/api/calibration/{cid}/submit")
def submit_calibration(cid: int, body: dict = Body(...)):
    if not (body.get("plan") or "").strip():
        err(400, "write the plan first")
    return {"id": calibration.submit(store, cid, body.get("author", ""), body["plan"].strip(), body.get("confusions", ""))}


# --- UI --------------------------------------------------------------------------------------------
if (UI_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=UI_DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        return JSONResponse({"detail": "not found"}, status_code=404)
    f = UI_DIST / path
    if path and f.is_file():
        return FileResponse(f)
    index = UI_DIST / "index.html"
    if index.exists():
        # never cache the page itself: it names the current build's hashed assets
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": "UI not built: run `npm --prefix workbench/ui install && npm --prefix workbench/ui run build`"}, status_code=503)


def main(argv=None):
    import argparse

    import uvicorn
    ap = argparse.ArgumentParser(prog="dsb workbench", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="run the workbench server and UI")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    sub.add_parser("gemini-batch", help="probe the Gemini Batch API with real judge requests (see dsb.workbench.gemini_batch)", add_help=False)
    r = sub.add_parser("run", help="create and execute a run headless, from a JSON or YAML config (same fields as POST /api/runs)")
    r.add_argument("config")
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "gemini-batch":
        from dsb.workbench import gemini_batch
        return gemini_batch.main(argv[1:])
    args = ap.parse_args(argv)
    if args.cmd == "run":
        import yaml
        body = yaml.safe_load(pathlib.Path(args.config).read_text())
        runner.recover(store)
        if not store.endpoints():
            import_ollama()
        rid = runner.create_run(store, body.get("name") or "headless run", body.get("selection") or {}, body["systems"], body["roles"],
                                repeats=body.get("repeats", 1), concurrency=body.get("concurrency", 4), notes=body.get("notes", ""), case_list=body.get("cases"),
                                judge_phase=body.get("judge_phase"), harness_mode=body.get("harness_mode", "reader"),
                                readers=body.get("readers", 3), budget_usd=body.get("budget_usd"),
                                approve_above_usd=body.get("approve_above_usd", 2.0))
        runner.start(store, rid)
        print(f"run {rid}: {_progress(rid)['total']} conversations", flush=True)
        while runner.job(rid):
            time.sleep(10)
            print(f"run {rid}: {_progress(rid)}", flush=True)
        print(json.dumps({s: {"transcript": v["transcript"], "plan": v["plan"], "gap": v.get("gap")} for s, v in metrics.run_report(store, rid)["systems"].items()}, indent=1))
        return 0
    if args.cmd == "serve":
        if not (UI_DIST / "index.html").exists():
            print(f"note: the UI is not built ({pathlib.Path(UI_DIST).relative_to(ROOT)}); the API works, the pages will not.")
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0
