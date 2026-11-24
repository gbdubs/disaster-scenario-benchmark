"""Gemini Batch API: judging at half price, asynchronously.

    dsb workbench gemini-batch --model gemini-4-hydrogen --conversations 654,653 [--kinds transcript,plan]

The probe takes the judge requests the harness would send for the given conversations (captured from the real
judging code, against a scratch copy of the database, so nothing is written to the workbench), sends each one
twice, once interactively (generateContent) and once in a single inline batch (batchGenerateContent), and prints
token counts, API-equivalent cost and whether the two agree.

REST, no SDK. The key is read from GEMINI_API_KEY or ~/.config/dsb/GEMINI_API_KEY and sent in the x-goog-api-key
header. Creating a batch is not idempotent: every call to `submit` creates a new job.
"""
import argparse
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import urllib.error
import urllib.request

from dsb.workbench import providers

# $ per million tokens, standard (interactive) rates; batch is half. Output includes thinking.
PRICES = {"gemini-4-hydrogen": (1.50, 7.50), "gemini-4-neon": (3.00, 15.00)}
TERMINAL = {"JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED",
            "BATCH_STATE_SUCCEEDED", "BATCH_STATE_FAILED", "BATCH_STATE_CANCELLED", "BATCH_STATE_EXPIRED"}


def _key():
    k = providers._key({}, "GEMINI_API_KEY")
    if not k:
        raise SystemExit("no Gemini API key: set GEMINI_API_KEY or write it to ~/.config/dsb/GEMINI_API_KEY (chmod 600)")
    return k


def _http(method, path, body=None, timeout=120):
    req = urllib.request.Request(f"{providers.GEMINI_BASE}/{path.lstrip('/')}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"x-goog-api-key": _key(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise providers.ProviderError(f"HTTP {e.code} {method} {path}: {e.read()[:600].decode(errors='replace')}") from e


def submit(model, keyed_requests, display_name):
    """keyed_requests: [(key, GenerateContentRequest body)]. Returns the batch resource (its `name` is the handle)."""
    body = {"batch": {"display_name": display_name, "input_config": {"requests": {"requests": [
        {"request": req, "metadata": {"key": key}} for key, req in keyed_requests]}}}}
    return _http("POST", f"models/{model}:batchGenerateContent", body)


def get(name):
    return _http("GET", name)


def state_of(b):
    return (b.get("metadata") or {}).get("state") or b.get("state") or ("JOB_STATE_SUCCEEDED" if b.get("done") and not b.get("error") else None)


def wait(name, every=10, limit=3 * 3600, log=print):
    t0 = time.time()
    while True:
        b = get(name)
        st = state_of(b)
        log(f"  {time.strftime('%H:%M:%S')} {name}: {st} ({int(time.time() - t0)}s)")
        if st in TERMINAL or b.get("done"):
            return b
        if time.time() - t0 > limit:
            raise TimeoutError(f"{name} still {st} after {limit}s")
        time.sleep(every)


def _find(obj, key):
    """The first value under `key` anywhere in a nested JSON object (the docs show inlined results in more than one place)."""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = _find(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find(v, key)
            if r is not None:
                return r
    return None


def results(b, keys):
    """{key: Reply or ProviderError} from a finished batch with inline requests, matched by metadata.key when the
    service echoes it, otherwise by position (requests and results are in the same order)."""
    inl = _find(b, "inlinedResponses")
    if isinstance(inl, dict):
        inl = inl.get("inlinedResponses") or []
    out = {}
    for i, item in enumerate(inl or []):
        k = (item.get("metadata") or {}).get("key") or (keys[i] if i < len(keys) else f"#{i}")
        if item.get("error"):
            out[k] = providers.ProviderError(json.dumps(item["error"])[:300])
            continue
        try:
            out[k] = providers.gemini_reply(item.get("response") or {})
        except providers.ProviderError as e:
            out[k] = e
    return out


def raw_results(b, keys):
    """{key: ("ok", GenerateContentResponse dict) | ("error", message)} from a finished batch."""
    inl = _find(b, "inlinedResponses")
    if isinstance(inl, dict):
        inl = inl.get("inlinedResponses") or []
    out = {}
    for i, item in enumerate(inl or []):
        k = (item.get("metadata") or {}).get("key") or (keys[i] if i < len(keys) else f"#{i}")
        out[k] = ("error", json.dumps(item["error"])[:500]) if item.get("error") else ("ok", item.get("response") or {})
    return out


def cancel(name):
    return _http("POST", f"{name}:cancel", {})


def delete(name):
    return _http("DELETE", name)


# --- the probe --------------------------------------------------------------------------------------
class _Captured(Exception):
    pass


def capture_requests(conversation_ids, kinds, db_path):
    """The exact (system, messages, schema) the harness sends to a judge, per conversation and kind."""
    from dsb.workbench.harness import Harness
    from dsb.workbench.store import Store
    tmp = os.path.join(tempfile.mkdtemp(prefix="dsb-batch-"), "scratch.sqlite")
    src, dst = sqlite3.connect(db_path), sqlite3.connect(tmp)
    src.backup(dst)
    src.close()
    dst.close()
    st = Store(tmp)
    h = Harness(st)
    seen = []

    def capture(endpoint, system, messages, schema=None, timeout=900):
        seen.append((system, messages, schema))
        raise _Captured()

    real = providers.chat
    providers.chat = capture
    try:
        out = []
        ep = {"id": "capture", "provider": "gemini", "model": "capture"}
        fns = {"transcript": h.judge_transcript, "plan": h.judge_plan, "trajectory": h.judge_trajectory, "safety": h.review_safety}
        for cid in conversation_ids:
            for kind in kinds:
                seen.clear()
                fns[kind](st.conversation(cid), ep)        # stops at the first model call; errors stay in the scratch copy
                if seen:
                    out.append((f"{cid}:{kind}", *seen[0]))
        return out
    finally:
        providers.chat = real
        shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)


def _cost(model, r, batch):
    pin, pout = PRICES.get(model, (0, 0))
    f = 0.5 if batch else 1.0
    return f * (r.tokens_in * pin + r.tokens_out * pout) / 1e6


def probe(model, conversation_ids, kinds, thinking_level, db_path):
    reqs = capture_requests(conversation_ids, kinds, db_path)
    opts = {"thinking_level": thinking_level} if thinking_level else {}
    print(f"{len(reqs)} judge requests captured: {', '.join(k for k, *_ in reqs)}\n")
    keyed = [(k, providers.gemini_request(system, msgs, schema, opts)) for k, system, msgs, schema in reqs]

    print("Batch: submitting ...")
    b = submit(model, keyed, f"dsb-probe-{int(time.time())}")
    name = b.get("name")
    print(f"  created {name}")
    t_batch0 = time.time()

    print("\nInteractive (generateContent), meanwhile:")
    ep = {"id": f"gemini:{model}", "provider": "gemini", "model": model, "options": opts}
    inter = {}
    for k, system, msgs, schema in reqs:
        t0 = time.time()
        try:
            inter[k] = providers.chat(ep, system, msgs, schema=schema)
            print(f"  {k}: {time.time() - t0:.0f}s  {inter[k].thinking}")
        except providers.ProviderError as e:
            inter[k] = e
            print(f"  {k}: ERROR {e}")

    print("\nBatch: waiting ...")
    done = wait(name)
    batch_secs = time.time() - t_batch0
    got = results(done, [k for k, _ in keyed])
    print(f"  finished {state_of(done)} in {batch_secs:.0f}s; stats {json.dumps(_find(done, 'batchStats'))}")

    print(f"\n{'request':22} {'mode':12} {'prompt':>7} {'output':>7} {'cost':>9}  verdict")
    tot = {"interactive": 0.0, "batch": 0.0}
    for k, *_ in reqs:
        for mode, r in (("interactive", inter.get(k)), ("batch", got.get(k))):
            if isinstance(r, providers.Reply):
                c = _cost(model, r, mode == "batch")
                tot[mode] += c
                try:
                    v = json.loads(r.text)
                    verdict = {x: v.get(x) for x in ("acceptance", "anchor", "decision") if x in v} or {"plans": [p.get("decision") for p in v.get("plans") or []]}
                except json.JSONDecodeError:
                    verdict = "unparseable JSON"
                print(f"{k:22} {mode:12} {r.tokens_in:7} {r.tokens_out:7} ${c:8.5f}  {verdict}  {r.thinking}")
            else:
                print(f"{k:22} {mode:12} {'':>7} {'':>7} {'':>9}  ERROR {r}")
    print(f"\ntotal: interactive ${tot['interactive']:.5f}, batch ${tot['batch']:.5f} (API prices {PRICES.get(model)} $/M in/out; batch at half)")
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(prog="dsb workbench gemini-batch", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="gemini-4-hydrogen")
    ap.add_argument("--conversations", required=True, help="comma-separated conversation ids")
    ap.add_argument("--kinds", default="transcript,plan")
    ap.add_argument("--thinking-level", default="medium")
    ap.add_argument("--db", default=None)
    args = ap.parse_args(argv)
    from dsb.workbench.store import DB_PATH
    probe(args.model, [int(x) for x in args.conversations.split(",")], args.kinds.split(","), args.thinking_level, args.db or DB_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
