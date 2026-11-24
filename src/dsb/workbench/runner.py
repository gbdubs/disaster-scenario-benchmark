"""Runs: choosing cases, creating conversations, executing them in the background, judging, re-judging.

A run's config is snapshotted when it is created, endpoints and systems included, so that editing an endpoint
later does not change what an old run means. Runs survive restarts: on start-up, anything that was running is
put back in the queue, and `resume` carries on from the first conversation that is not done.

    config = {
      "cases": [{"case_id": "H-WAT-0003", "variant": null}, ...],
      "selection": {...},                     # how the cases were chosen, for display
      "systems": ["<system id>", ...],        # systems under test
      "repeats": 2,
      "roles": {"person": "<endpoint>", "takeaway": "<endpoint>", "judges": [...], "plan_judges": [...]},
      "concurrency": 4,
      "judge_phase": "after",                 # or "inline"; see `start`
      "snapshot": {"endpoints": {...}, "systems": {...}},
      "versions": {"prompts": ..., "harness_prompts": ..., "cases_data": ...},
    }
"""
import concurrent.futures as cf
import json
import random
import threading
import time
import traceback

from dsb.evaluation import prompts
from dsb.paths import ROOT
from dsb.workbench import batching, cases, providers
from dsb.workbench.harness import Harness, Stopped

_jobs: dict[int, dict] = {}
_jobs_lock = threading.Lock()


def data_version():
    try:
        return json.loads((ROOT / "data.lock.json").read_text())["segments"]["cases"]["version"]
    except (OSError, KeyError, json.JSONDecodeError):
        return None


def current_versions():
    return {"prompts": prompts.PROMPT_VERSION, "harness_prompts": prompts.HARNESS_PROMPT_VERSION, "cases_data": data_version()}


def select_cases(sel):
    """Case list from a selection: filters over the manifest, then a seeded sample.

    sel keys (all optional): ids, split ("dev"|"test"|"any"), eligible_only, timescale, area, difficulty,
    severity (each a list), n, seed, fanout ("skip"|"first"|"all").
    """
    rows = [r for r in cases.manifest() if cases.runnable(r)]
    if sel.get("ids"):
        want = set(sel["ids"])
        rows = [r for r in rows if r["id"] in want]
    else:
        if sel.get("split", "dev") != "any":
            rows = [r for r in rows if r.get("split") == sel.get("split", "dev")]
        if sel.get("eligible_only", True):
            rows = [r for r in rows if r.get("eligible")]
        for k in ("timescale", "area", "difficulty", "severity"):
            if sel.get(k):
                rows = [r for r in rows if r.get(k) in set(sel[k])]
        fan = sel.get("fanout", "skip")
        if fan == "skip":
            rows = [r for r in rows if not r.get("variants")]
        rows.sort(key=lambda r: r["id"])
        random.Random(f"workbench-{sel.get('seed', 1)}").shuffle(rows)
        if sel.get("n"):
            rows = rows[: int(sel["n"])]
    out = []
    for r in rows:
        if r.get("variants"):
            vs = cases.variants(r["id"])
            for v in vs if sel.get("fanout") == "all" else vs[:1]:
                out.append({"case_id": r["id"], "variant": v})
        else:
            out.append({"case_id": r["id"], "variant": None})
    return out


def create_run(store, name, selection, systems, roles, repeats=1, concurrency=4, notes="", case_list=None, judge_phase=None,
               harness_mode="reader", readers=3, budget_usd=None, approve_above_usd=2.0):
    case_list = case_list if case_list is not None else select_cases(selection)
    if not case_list:
        raise ValueError("the selection matches no runnable cases")
    eps = {e["id"]: e for e in store.endpoints()}
    syss = {s["id"]: s for s in store.systems()}
    roles = {**roles, "safety_judges": roles.get("safety_judges", roles.get("judges", []))}
    roles = {**roles, "takeaway": roles.get("takeaway") or roles["person"]}     # reader mode has no comprehension model
    need = {roles["person"], roles["takeaway"], *roles.get("judges", []), *roles.get("plan_judges", []), *roles["safety_judges"]}
    for sid in systems:
        if sid not in syss:
            raise ValueError(f"unknown system {sid}")
        need.add(syss[sid]["endpoint_id"])
        if syss[sid].get("transform_endpoint_id"):
            need.add(syss[sid]["transform_endpoint_id"])
    missing = [e for e in need if e not in eps]
    if missing:
        raise ValueError(f"unknown endpoints: {', '.join(missing)}")
    judge_eps = [eps[e] for e in {*roles.get("judges", []), *roles.get("plan_judges", []), *roles["safety_judges"]}]
    if judge_phase not in ("after", "inline", "batch"):
        # batch judging by default whenever a judge can be batched; after playing otherwise
        judge_phase = "batch" if any(batching.batchable(e) for e in judge_eps) else "after"
    config = {"cases": case_list, "selection": selection, "systems": list(systems), "repeats": int(repeats), "roles": roles,
              "concurrency": int(concurrency), "judge_phase": judge_phase,
              "budget_usd": None if budget_usd in (None, "") else float(budget_usd),
              "approve_above_usd": None if approve_above_usd in (None, "") else float(approve_above_usd),
              "harness_mode": harness_mode if harness_mode in ("reader", "takeaway") else "reader", "readers": max(1, int(readers)),
              "snapshot": {"endpoints": {e: eps[e] for e in need}, "systems": {s: syss[s] for s in systems}},
              "versions": current_versions()}
    rid = store.create_run(name, config, notes)
    # System by system: with local models, interleaving systems makes the server swap models in and out of memory.
    for sid in systems:
        for rep in range(int(repeats)):
            for c in case_list:
                store.insert("conversations", {"run_id": rid, "case_id": c["case_id"], "variant": c.get("variant"), "system_id": sid, "rep": rep, "status": "queued"})
    return rid


def recover(store):
    """After a restart: nothing can still be running. Runs waiting in the queue stay queued."""
    store.db.execute("UPDATE runs SET status='interrupted' WHERE status='running' AND id IN (SELECT run_id FROM conversations WHERE status!='done')")
    store.db.execute("UPDATE conversations SET status='queued' WHERE status='running'")


def scheduler(store, interval=10, stop=None):
    """Start queued runs one at a time, oldest first, whenever no run is playing or judging.

    One local GPU is best used by one run at a time; queue runs instead of starting them together."""
    stop = stop or threading.Event()

    def loop():
        while not stop.wait(interval):
            try:
                if active():
                    continue
                nxt = store.one("SELECT id FROM runs WHERE status='queued' ORDER BY id LIMIT 1")
                if nxt:
                    start(store, nxt["id"])
            except Exception:  # noqa: BLE001
                traceback.print_exc()

    threading.Thread(target=loop, name="run-scheduler", daemon=True).start()
    return stop


def job(run_id):
    with _jobs_lock:
        j = _jobs.get(run_id)
        return j if j and j["thread"].is_alive() else None


def active():
    with _jobs_lock:
        return {rid: j["kind"] for rid, j in _jobs.items() if j["thread"].is_alive()}


def _launch(run_id, kind, target):
    with _jobs_lock:
        cur = _jobs.get(run_id)
        if cur and cur["thread"].is_alive():
            raise RuntimeError(f"run {run_id} already has a {cur['kind']} job")
        stop = threading.Event()
        t = threading.Thread(target=target, args=(stop,), name=f"run-{run_id}-{kind}", daemon=True)
        _jobs[run_id] = {"thread": t, "stop": stop, "kind": kind, "started": time.time()}
        t.start()


def cancel(run_id):
    j = job(run_id)
    if j:
        j["stop"].set()
        return True
    return False


def resolve(config):
    eps = config["snapshot"]["endpoints"]
    systems = {}
    for sid, s in config["snapshot"]["systems"].items():
        systems[sid] = {**s, "endpoint": eps[s["endpoint_id"]], "transform_endpoint": eps.get(s.get("transform_endpoint_id") or "")}
    r = config["roles"]
    roles = {"person": eps[r["person"]], "takeaway": eps[r["takeaway"]], "judges": [eps[e] for e in r.get("judges", [])],
             "plan_judges": [eps[e] for e in r.get("plan_judges", [])],
             # runs created before the safety review have no safety_judges; they get none unless re-judged
             "safety_judges": [eps[e] for e in r.get("safety_judges", []) if e in eps]}
    return systems, roles


def judge_steps(harness, roles, kinds=("transcript", "safety", "plan", "trajectory"), only=None):
    """(kind, function, endpoints) in dependency order: the safety review before the plan and trajectory judges,
    which are given its confirmed findings as extra harm items."""
    pick = (lambda eps: [e for e in eps if e["id"] in only]) if only else (lambda eps: eps)
    steps = [("transcript", harness.judge_transcript, pick(roles["judges"])), ("safety", harness.review_safety, pick(roles["safety_judges"])),
             ("plan", harness.judge_plan, pick(roles["plan_judges"])), ("trajectory", harness.judge_trajectory, pick(roles["plan_judges"]))]
    return [s for s in steps if s[0] in kinds]


def judge_conversation(store, conv, steps, force=False):
    """Judge whatever is missing (or everything, with force). Returns (errors, deferred): deferred is true when some
    request went to a batch, in which case the conversation is judged further once the batch is back. Plan and
    trajectory judgments wait while the safety review is waiting."""
    have = set() if force else {(j["kind"], j["judge_id"]) for j in store.judgments(conv["id"]) if j["status"] == "done"}
    errors, deferred, safety_waiting = [], False, False
    for kind, fn, eps in steps:
        if kind in ("plan", "trajectory") and safety_waiting:
            deferred = True
            continue
        for ep in eps:
            if (kind, ep["id"]) in have:
                continue
            try:
                row = fn(conv, ep)
            except providers.Deferred:
                deferred = True
                safety_waiting = safety_waiting or kind == "safety"
                continue
            if row.get("skipped"):
                continue
            if row.get("status") != "done":
                errors.append(f"{kind} judge {ep['id']}: {row.get('error')}")
    return errors, deferred


def start(store, run_id, retry_errors=True):
    """Execute every conversation in the run that is not done, in the background.

    With `judge_phase: "after"` (the default) every conversation is played first and judged afterwards, so the judge
    model never competes with the person, comprehension and system models for the same GPU. A conversation that has
    been played but not yet judged has status `played`. With `judge_phase: "inline"` each conversation is judged as soon
    as it is played, which suits hosted judges.
    """
    run = store.run(run_id)
    config = run["config"]
    systems, roles = resolve(config)
    inline = config.get("judge_phase", "after") == "inline"

    def target(stop):
        harness = Harness(store, should_stop=stop.is_set)
        # Record what actually executed: a run created under one harness version may be resumed under another.
        cfg = store.run(run_id)["config"]
        cfg.setdefault("executions", []).append({"started": time.time(), "versions": current_versions()})
        store.update("runs", run_id, {"status": "running", "started": run.get("started") or time.time(), "config": cfg})
        statuses = ("queued", "error", "cancelled") if retry_errors else ("queued", "cancelled")
        workers = max(1, int(config.get("concurrency", 4)))

        def fail(cid, e):
            store.update("conversations", cid, {"status": "error", "finished": time.time(),
                                                "error": f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}"[:3000]})

        steps = judge_steps(harness, roles)

        def judge(conv):
            """Judge whatever is missing. Returns the errors; a conversation is done only when every judge succeeded."""
            return judge_conversation(store, conv, steps)[0]

        def settle(cid, errors):
            if errors:
                store.update("conversations", cid, {"status": "played", "error": "judging failed (resume to retry): " + "; ".join(errors)[:2000]})
            else:
                store.update("conversations", cid, {"status": "done", "error": None})

        def play(conv):
            if stop.is_set():
                return
            store.clear_conversation(conv["id"])
            store.update("conversations", conv["id"], {"status": "running", "started": time.time(), "error": None, "finished": None})
            try:
                harness.play(conv, systems[conv["system_id"]], roles, mode=config.get("harness_mode", "takeaway"),
                             readers=config.get("readers", 3))
                store.update("conversations", conv["id"], {"status": "played", "finished": time.time()})
                if inline:
                    settle(conv["id"], judge(store.conversation(conv["id"])))
            except Stopped:
                store.update("conversations", conv["id"], {"status": "cancelled", "finished": time.time()})
            except Exception as e:  # noqa: BLE001
                fail(conv["id"], e)

        def judge_one(conv):
            if stop.is_set():
                return
            try:
                settle(conv["id"], judge(conv))
            except Stopped:
                pass
            except Exception as e:  # noqa: BLE001
                fail(conv["id"], e)

        todo = [c for c in store.conversations(run_id) if c["status"] in statuses]
        with cf.ThreadPoolExecutor(max_workers=workers) as ex:
            list(ex.map(play, todo))
        if not stop.is_set():
            played = [c for c in store.conversations(run_id) if c["status"] == "played"]
            if config.get("judge_phase") == "batch":
                # batch judging: requests for batch-capable endpoints go out in waves, at half price, with cost controls
                batching.run_waves(store, run_id, played, lambda conv: judge_conversation(store, conv, steps), settle, config, stop,
                                   lambda st: store.update("runs", run_id, {"status": st}), workers=workers)
            else:
                with cf.ThreadPoolExecutor(max_workers=workers) as ex:
                    list(ex.map(judge_one, played))
        left = store.one("SELECT COUNT(*) AS n FROM conversations WHERE run_id=? AND status!='done'", (run_id,))["n"]
        status = "cancelled" if stop.is_set() else ("done" if left == 0 else "done with errors")
        store.update("runs", run_id, {"status": status, "finished": time.time()})

    _launch(run_id, "play", target)


def rejudge(store, run_id, judge_ids, kinds=("transcript", "safety", "plan", "trajectory"), force=False, batch=None):
    """Add (or redo) judgments on a run's finished conversations with other judge models: judge agreement,
    or a better judge on old transcripts, without playing anything again."""
    eps = {e["id"]: e for e in store.endpoints()}
    judges = [eps[j] for j in judge_ids]

    if batch is None:
        batch = all(batching.batchable(j) for j in judges)

    def target(stop):
        harness = Harness(store, should_stop=stop.is_set)
        if batch:
            run = store.run(run_id)
            before = run["status"]
            roles = {"judges": judges, "safety_judges": judges, "plan_judges": judges}
            steps = judge_steps(harness, roles, kinds)
            convs = [c for c in store.conversations(run_id) if c["status"] == "done"]
            batching.run_waves(store, run_id, convs, lambda conv: judge_conversation(store, conv, steps, force=force), lambda cid, errors: None,
                               run["config"], stop, lambda st: store.update("runs", run_id, {"status": st if st != "running" else before}))
            store.update("runs", run_id, {"status": before})
            _record_added_judges(store, run_id, judges, kinds)
            return
        have = {(j["conversation_id"], j["kind"], j["judge_id"]) for j in store.judgments(run_id=run_id) if j["status"] == "done"}
        order = {"transcript": 0, "safety": 1, "plan": 2, "trajectory": 3}
        fns = {"transcript": harness.judge_transcript, "safety": harness.review_safety, "plan": harness.judge_plan, "trajectory": harness.judge_trajectory}
        convs = [c for c in store.conversations(run_id) if c["status"] == "done"]

        def one(conv):
            # per conversation, in order: the plan judge uses the safety review's findings
            for kind in sorted(kinds, key=order.get):
                for ep in judges:
                    if stop.is_set():
                        return
                    if force or (conv["id"], kind, ep["id"]) not in have:
                        try:
                            fns[kind](conv, ep)
                        except Stopped:
                            return

        with cf.ThreadPoolExecutor(max_workers=8) as ex:
            list(ex.map(one, convs))
        _record_added_judges(store, run_id, judges, kinds)

    _launch(run_id, "judge", target)


def _record_added_judges(store, run_id, judges, kinds):
    """Added judges are kept apart from the run's own: headline numbers stay with the primary judges, and the
    added ones feed agreement and can be selected in the report."""
    run = store.run(run_id)
    cfg = run["config"]
    for kind, key in (("transcript", "judges"), ("safety", "safety_judges"), ("plan", "plan_judges")):
        if kind in kinds:
            extra = [j["id"] for j in judges if j["id"] not in cfg["roles"].get(key, [])]
            cfg["roles"]["extra_" + key] = list(dict.fromkeys(cfg["roles"].get("extra_" + key, []) + extra))
    for j in judges:
        cfg["snapshot"]["endpoints"].setdefault(j["id"], j)
    store.update("runs", run_id, {"config": cfg})
