"""Batch judging: judge a whole run through the Gemini Batch API, at half price, with cost controls.

How it works. The judging code is not rewritten for batches. In batch mode a hook (providers.set_hook) sees every
request for a batch-capable endpoint first. If the request was already answered in an earlier batch, the stored
answer is returned; otherwise the request is queued and the judge function stops (providers.Deferred). After each
pass over the run, everything queued is sent as one batch per model (a "wave"); when it is back, the pass is run
again, and judging continues from where it stopped. The waves follow the dependencies by themselves: transcript
judgments and safety findings first, then the safety verifications, then the plan and trajectory judgments that
use the confirmed findings.

Controls, per run (run config, editable while the run is going):
  budget_usd          hard cap on what the run's batches may cost, estimated before each wave; a wave that would go
                      over it waits for an explicit decision
  approve_above_usd   a wave estimated above this waits for approval (default $2); below it goes ahead
Every wave's estimate, every batch's state and every request's actual cost (from the usage the API reports) are
stored, so progress and spend can be watched while it runs and audited afterwards. Stopping the run cancels its
in-flight batches. Batches survive a restart of the workbench: on resume, jobs still running at Google are
waited for, not resent.

Requests are sorted by role and case before they are sent, so requests that share a long prompt prefix (the same
case's rubric) are next to each other, which helps the API's automatic prompt caching.
"""
import hashlib
import json
import time

from dsb.workbench import gemini_batch, pricing, providers

MAX_REQUESTS_PER_BATCH = 500
MAX_BYTES_PER_BATCH = 15 * 1024 * 1024        # inline batches must stay under 20 MB
POLL_SECONDS = 15


def batchable(endpoint):
    return endpoint.get("provider") == "gemini" and (endpoint.get("options") or {}).get("batch", True) is not False


def request_key(endpoint, body):
    return hashlib.sha256(json.dumps({"model": endpoint["model"], "endpoint": endpoint["id"], "body": body}, sort_keys=True).encode()).hexdigest()[:32]


class Collector:
    """The hook for one pass over a run."""

    def __init__(self, store, run_id, wave):
        self.store, self.run_id, self.wave = store, run_id, wave

    def __call__(self, endpoint, system, messages, schema):
        if not batchable(endpoint):
            return None
        body = providers.gemini_request(system, messages, schema, endpoint.get("options"))
        key = request_key(endpoint, body)
        row = self.store.one("SELECT * FROM batch_requests WHERE key=?", (key,))
        if row and row["status"] == "done":
            resp = row["response"]
            r = providers.gemini_reply(json.loads(resp) if isinstance(resp, str) else resp)
            r.thinking = f"[batch {row['batch_name']}, ${row['cost'] or 0:.5f}] " + r.thinking
            r.replayed = bool(row["consumed"])
            if not row["consumed"]:
                self.store.update("batch_requests", key, {"consumed": 1}, keycol="key")
            return r
        if row and row["status"] == "error":
            e = providers.ProviderError(f"batch request failed: {row['error']}")
            e.replayed = bool(row["consumed"])
            if not row["consumed"]:
                self.store.update("batch_requests", key, {"consumed": 1}, keycol="key")
            raise e
        if not row:
            ctx = providers.context()
            conv = self.store.conversation(ctx.get("conversation_id")) if ctx.get("conversation_id") else None
            text = system + "".join(m["content"] for m in messages)
            est_in = pricing.estimate_tokens(text)
            est_cost = pricing.cost(pricing.price_for(endpoint), est_in, 0, expected_output(self.store, endpoint, ctx.get("role")), batch=True)
            try:
                self.store.insert("batch_requests", {
                    "key": key, "run_id": self.run_id, "conversation_id": ctx.get("conversation_id"), "role": ctx.get("role"),
                    "endpoint_id": endpoint["id"], "model": endpoint["model"], "case_id": conv and conv["case_id"], "wave": self.wave,
                    "request": body, "est_tokens_in": est_in, "est_cost": est_cost, "status": "new", "created": time.time()})
            except Exception:  # noqa: BLE001  (another worker queued the same request)
                pass
        raise providers.Deferred()


def expected_output(store, endpoint, role):
    """Mean output tokens this endpoint produced for this role so far, or a default."""
    r = store.one("SELECT AVG(tokens_out) AS n, COUNT(*) AS c FROM calls WHERE endpoint_id=? AND role=? AND error IS NULL AND tokens_out>0",
                  (endpoint["id"], role))
    if r and r["c"] and r["c"] >= 3:
        return int(r["n"])
    return pricing.DEFAULT_OUTPUT.get(role, 3000)


# --- spend and controls ------------------------------------------------------------------------------
def spend(store, run_id):
    r = store.one("SELECT COALESCE(SUM(cost),0) AS spent, COUNT(*) AS n FROM batch_requests WHERE run_id=? AND status IN ('done','error')", (run_id,))
    return r["spent"], r["n"]


def summary(store, run_id):
    spent, _ = spend(store, run_id)
    by_status = {r["status"]: {"n": r["n"], "est": r["est"], "cost": r["cost"]} for r in store.q(
        "SELECT status, COUNT(*) AS n, COALESCE(SUM(est_cost),0) AS est, COALESCE(SUM(cost),0) AS cost FROM batch_requests WHERE run_id=? GROUP BY status", (run_id,))}
    by_role = store.q("SELECT role, COUNT(*) AS n, COALESCE(SUM(cost),0) AS cost, AVG(json_extract(usage,'$.prompt')) AS prompt, "
                      "AVG(json_extract(usage,'$.cached')) AS cached, AVG(json_extract(usage,'$.output')) AS output FROM batch_requests "
                      "WHERE run_id=? AND status='done' GROUP BY role", (run_id,))
    return {"spent": round(spent, 5), "requests": by_status, "by_role": by_role,
            "batches": store.q("SELECT * FROM batches WHERE run_id=? ORDER BY created", (run_id,)),
            "approvals": store.q("SELECT * FROM approvals WHERE run_id=? ORDER BY wave", (run_id,))}


def await_approval(store, run_id, wave, rows, config, stop, set_status):
    """Decide whether this wave may be sent: within budget and under the approval threshold it goes; otherwise it
    waits for a decision in the workbench. Returns True to send, False to stop judging."""
    est = sum(r["est_cost"] or 0 for r in rows)
    spent, _ = spend(store, run_id)
    budget = config.get("budget_usd")
    threshold = config.get("approve_above_usd", 2.0)
    over_budget = budget is not None and spent + est > float(budget)
    needs = over_budget or (threshold is not None and est > float(threshold))
    existing = store.one("SELECT * FROM approvals WHERE run_id=? AND wave=?", (run_id, wave))
    if existing and existing["status"] in ("approved", "auto"):
        return True
    if not needs:
        store.insert("approvals", {"run_id": run_id, "wave": wave, "requests": len(rows), "est_cost": est, "status": "auto",
                                   "reason": f"estimated ${est:.2f}, under the ${threshold} threshold", "created": time.time(), "decided": time.time()}, replace=True)
        return True
    reason = (f"would take spend to ${spent + est:.2f}, over the ${float(budget):.2f} budget" if over_budget
              else f"estimated ${est:.2f}, over the ${float(threshold):.2f} approval threshold")
    if not existing or existing["status"] not in ("pending", "rejected"):
        store.insert("approvals", {"run_id": run_id, "wave": wave, "requests": len(rows), "est_cost": est, "status": "pending",
                                   "reason": reason, "created": time.time()}, replace=True)
    set_status("waiting for approval")
    while not stop.is_set():
        a = store.one("SELECT status FROM approvals WHERE run_id=? AND wave=?", (run_id, wave))
        if a["status"] == "approved":
            set_status("running")
            return True
        if a["status"] == "rejected":
            return False
        time.sleep(2)
    return False


def decide(store, run_id, wave, approve):
    store.db.execute("UPDATE approvals SET status=?, decided=? WHERE run_id=? AND wave=? AND status='pending'",
                     ("approved" if approve else "rejected", time.time(), run_id, wave))


# --- sending and collecting --------------------------------------------------------------------------
def submit(store, run_id, wave, rows):
    """Send queued requests: one batch per model, split to stay within the inline size limits, sorted so that
    requests sharing a prompt prefix sit together."""
    by_model = {}
    for r in sorted(rows, key=lambda r: (r["model"], r["role"] or "", r["case_id"] or "", r["conversation_id"] or 0)):
        by_model.setdefault((r["model"], r["endpoint_id"]), []).append(r)
    names = []
    for (model, endpoint_id), group in by_model.items():
        chunk, size = [], 0
        chunks = []
        for r in group:
            b = len(json.dumps(r["request"]))
            if chunk and (len(chunk) >= MAX_REQUESTS_PER_BATCH or size + b > MAX_BYTES_PER_BATCH):
                chunks.append(chunk)
                chunk, size = [], 0
            chunk.append(r)
            size += b
        if chunk:
            chunks.append(chunk)
        for i, ch in enumerate(chunks):
            created = gemini_batch.submit(model, [(r["key"], r["request"]) for r in ch], f"dsb-run{run_id}-wave{wave}-{i + 1}")
            name = created["name"]
            names.append(name)
            store.insert("batches", {"name": name, "run_id": run_id, "wave": wave, "endpoint_id": endpoint_id, "model": model,
                                     "state": gemini_batch.state_of(created) or "PENDING", "requests": len(ch), "succeeded": 0, "failed": 0,
                                     "est_cost": sum(r["est_cost"] or 0 for r in ch), "cost": 0, "created": time.time()})
            for r in ch:
                store.update("batch_requests", r["key"], {"status": "submitted", "batch_name": name, "wave": wave}, keycol="key")
    return names


def collect(store, name, b):
    """Store a finished batch's answers, with each request's actual cost."""
    rows = {r["key"]: r for r in store.q("SELECT * FROM batch_requests WHERE batch_name=?", (name,))}
    got = gemini_batch.raw_results(b, list(rows))
    total = 0.0
    ok = failed = 0
    batch_state = gemini_batch.state_of(b)
    for key, row in rows.items():
        if row["status"] != "submitted":
            continue
        kind, payload = got.get(key, ("error", f"no result in batch ({batch_state})"))
        ep = store.endpoint(row["endpoint_id"]) or {"model": row["model"]}
        if kind == "ok":
            u = payload.get("usageMetadata") or {}
            usage = {"prompt": u.get("promptTokenCount") or 0, "cached": u.get("cachedContentTokenCount") or 0,
                     "output": (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0), "thinking": u.get("thoughtsTokenCount") or 0}
            c = pricing.cost(pricing.price_for(ep), usage["prompt"], usage["cached"], usage["output"], batch=True)
            total += c
            ok += 1
            store.update("batch_requests", key, {"status": "done", "response": payload, "usage": usage, "cost": c, "done_at": time.time()}, keycol="key")
        else:
            failed += 1
            store.update("batch_requests", key, {"status": "error", "error": payload, "cost": 0, "done_at": time.time()}, keycol="key")
    store.update("batches", name, {"state": batch_state, "succeeded": ok, "failed": failed, "cost": total, "finished": time.time()}, keycol="name")


def wait_all(store, names, stop):
    """Poll until every batch is finished, recording progress. Stopping cancels the batches."""
    pending = list(names)
    while pending:
        if stop.is_set():
            for name in pending:
                try:
                    gemini_batch.cancel(name)
                except Exception:  # noqa: BLE001
                    pass
                store.update("batches", name, {"state": "CANCELLED (by the workbench)", "finished": time.time()}, keycol="name")
                store.db.execute("UPDATE batch_requests SET status='cancelled' WHERE batch_name=? AND status='submitted'", (name,))
            return False
        for name in list(pending):
            try:
                b = gemini_batch.get(name)
            except Exception as e:  # noqa: BLE001
                store.update("batches", name, {"error": str(e)[:300]}, keycol="name")
                continue
            st = gemini_batch.state_of(b)
            stats = gemini_batch._find(b, "batchStats") or {}
            store.update("batches", name, {"state": st, "succeeded": int(stats.get("successfulRequestCount") or 0),
                                           "failed": int(stats.get("failedRequestCount") or 0)}, keycol="name")
            if st in gemini_batch.TERMINAL:
                collect(store, name, b)
                pending.remove(name)
        if pending:
            stop.wait(POLL_SECONDS)
    return True


def run_waves(store, run_id, convs, judge_one, settle, config, stop, set_status, workers=8):
    """Judge `convs` in batch waves. judge_one(conv) judges what it can and returns (errors, deferred)."""
    import concurrent.futures as cf
    wave = (store.one("SELECT COALESCE(MAX(wave),0) AS w FROM batch_requests WHERE run_id=?", (run_id,))["w"] or 0)
    while not stop.is_set():
        collector = Collector(store, run_id, wave + 1)

        def one(conv):
            providers.set_hook(collector)
            try:
                errors, deferred = judge_one(conv)
                if not deferred:
                    settle(conv["id"], errors)
                return deferred
            finally:
                providers.set_hook(None)

        with cf.ThreadPoolExecutor(max_workers=workers) as ex:
            waiting = sum(1 for d in ex.map(one, convs) if d)
        # requests still running at Google (a resumed run) are waited for, not resent
        inflight = [r["name"] for r in store.q("SELECT DISTINCT batch_name AS name FROM batch_requests WHERE run_id=? AND status='submitted'", (run_id,))]
        new = store.q("SELECT * FROM batch_requests WHERE run_id=? AND status IN ('new','cancelled')", (run_id,))
        if not new and not inflight:
            return waiting == 0
        if new:
            wave += 1
            config = (store.run(run_id) or {}).get("config") or config     # budget and threshold can change mid-run
            if not await_approval(store, run_id, wave, new, config, stop, set_status):
                return False
            set_status(f"judging: batch wave {wave} sent")
            inflight += submit(store, run_id, wave, new)
        set_status(f"judging: waiting for batch wave {wave}")
        if not wait_all(store, inflight, stop):
            return False
        set_status("running")
    return False
