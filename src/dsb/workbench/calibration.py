"""Calibrating the comprehension model against people.

The plan score is only worth having if the simulated person comes away with roughly the plan a real person in
their shoes would. Calibration measures that: a human reads the case's person card and the conversation as the
person saw it, and writes, in character, what they would now do. The same plan judges grade the human plan and
the simulated plan. If they agree, the plan score tracks reality; if the simulated plans are systematically
better, the comprehension model is too generous (it reads like a model, not like the person).

About 30 items are enough to see a large bias. `pick` chooses them stratified across systems and transcript
scores, one conversation per case, so the set spans good, middling and bad assistant replies.
"""
import random
import statistics
import threading
import time

from dsb.workbench import cases, metrics
from dsb.workbench.harness import Harness


def items(store):
    return [r["conversation_id"] for r in store.q("SELECT conversation_id FROM calibration_items ORDER BY added")]


def pick(store, run_id, n=30, seed=1):
    rows = metrics.conversation_rows(store, run_id, judges=metrics.primary_judges(store.run(run_id)))
    rows = [r for r in rows if "transcript" in r and "plan" in r]
    have = set(items(store))
    rng = random.Random(f"calibration-{seed}")
    rng.shuffle(rows)
    bins = {}
    for r in rows:
        s = r["transcript"]["score"]
        b = "high" if s >= 0.75 else "mid" if s >= 0.25 else "low"
        bins.setdefault((b, r["system"]), []).append(r)
    chosen, used_cases = [], {store.conversation(c)["case_id"] for c in have if store.conversation(c)}
    keys = sorted(bins)
    while len(chosen) < n and any(bins.values()):
        for k in keys:
            while bins[k]:
                r = bins[k].pop()
                if r["case"] not in used_cases and r["conversation_id"] not in have:
                    chosen.append(r["conversation_id"])
                    used_cases.add(r["case"])
                    break
            if len(chosen) >= n:
                break
    for cid in chosen:
        store.insert("calibration_items", {"conversation_id": cid, "added": time.time()}, replace=True)
    return chosen


def remove(store, conversation_id):
    store.db.execute("DELETE FROM calibration_items WHERE conversation_id=?", (conversation_id,))


def submit(store, conversation_id, author, plan_text, confusions=""):
    """Store a human plan and grade it in the background with the plan judges of the conversation's run."""
    cal_id = store.insert("calibrations", {"conversation_id": conversation_id, "author": author or "anonymous", "plan": plan_text,
                                           "confusions": confusions, "judgments": {}, "created": time.time()})
    conv = store.conversation(conversation_id)
    run = store.run(conv["run_id"])
    eps = run["config"]["snapshot"]["endpoints"]
    judges = [eps[j] for j in run["config"]["roles"].get("plan_judges", []) if j in eps]

    def grade():
        h = Harness(store)
        out = {}
        human = {"plan": plan_text, "steps": [], "numbers": [], "still_unsure": [confusions] if confusions else [], "confidence": "medium"}
        for ep in judges:
            out[ep["id"]] = h.judge_plan(conv, ep, plan=human, kind="human_plan", store=False)
            store.update("calibrations", cal_id, {"judgments": out})

    threading.Thread(target=grade, daemon=True).start()
    return cal_id


def report(store):
    cals = store.q("SELECT * FROM calibrations ORDER BY id")
    pairs = []
    for c in cals:
        conv = store.conversation(c["conversation_id"])
        if not conv:
            continue
        sim = {j["judge_id"]: j for j in store.judgments(conv["id"]) if j["kind"] == "plan" and j["status"] == "done"}
        fm, _ = cases.load(conv["case_id"], conv.get("variant"))
        for jid, hj in (c["judgments"] or {}).items():
            if hj.get("status") != "done" or jid not in sim:
                continue
            pairs.append({"calibration_id": c["id"], "conversation_id": conv["id"], "case": conv["case_id"], "judge": jid, "author": c["author"],
                          "literacy": fm["user"].get("technical_literacy"), "human": hj["score"], "sim": sim[jid]["score"],
                          "human_acceptance": hj["acceptance"], "sim_acceptance": sim[jid]["acceptance"]})
    out = {"submitted": len(cals), "items": len(items(store)), "pairs": pairs}
    if len(pairs) >= 2:
        hs, ss = [p["human"] for p in pairs], [p["sim"] for p in pairs]
        try:
            corr = statistics.correlation(hs, ss)
        except statistics.StatisticsError:
            corr = None
        out["summary"] = {"n": len(pairs), "score_corr": None if corr is None else round(corr, 3),
                          "mean_abs_diff": round(statistics.fmean(abs(h - s) for h, s in pairs_hs(pairs)), 3),
                          "sim_minus_human": round(statistics.fmean(s - h for h, s in pairs_hs(pairs)), 3),
                          "acceptance_same": round(statistics.fmean(p["human_acceptance"] == p["sim_acceptance"] for p in pairs), 3)}
    return out


def pairs_hs(pairs):
    return [(p["human"], p["sim"]) for p in pairs]
