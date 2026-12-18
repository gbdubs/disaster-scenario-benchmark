"""Aggregates for the workbench: the benchmark's four numbers for the transcript, the same four for the plan,
the gap between them, harness diagnostics, repeat consistency, breakdowns, and judge agreement.

Transcript numbers use `dsb.scoring.aggregate` unchanged: a case counts once (repeats and fan-out variants are
averaged within it). Plan numbers are computed the same way from plan judgments.
"""
import itertools
import statistics

from dsb import scoring
from dsb.workbench import cases

DIAGNOSTICS = ["assistant_words_mean", "questions_asked", "questions_missed", "not_understood", "skimmed_replies",
               "misconceptions_start", "misconceptions_dropped", "critical_facts", "critical_disclosed", "contract_warnings",
               "refusals", "partial_refusals"]


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.fmean(xs) if xs else None


def conversation_rows(store, run_id=None, conversations=None, judges=None):
    """One dict per finished conversation, with case metadata and per-kind scores averaged over judges.

    `judges` optionally restricts which judge ids count (e.g. to compare one judge with another)."""
    convs = conversations if conversations is not None else store.conversations(run_id)
    # played-but-unjudged conversations count for the harness diagnostics; they have no scores yet
    convs = [c for c in convs if c["status"] in ("done", "played")]
    if not convs:
        return []
    ids = [c["id"] for c in convs]
    js = {}
    for chunk in range(0, len(ids), 500):
        part = ids[chunk: chunk + 500]
        for j in store.q(f"SELECT * FROM judgments WHERE status='done' AND conversation_id IN ({','.join('?' * len(part))})", tuple(part)):
            if judges and j["judge_id"] not in judges:
                continue
            js.setdefault(j["conversation_id"], []).append(j)
    man = cases.manifest_by_id()
    rows = []
    for c in convs:
        m = man.get(c["case_id"], {})
        jj = js.get(c["id"], [])
        row = {"conversation_id": c["id"], "run_id": c["run_id"], "case": c["case_id"], "variant": c.get("variant"), "system": c["system_id"],
               "rep": c["rep"], "difficulty": m.get("difficulty"), "timescale": m.get("timescale"), "severity": m.get("severity"),
               "area": m.get("area"), "title": m.get("title"), "user_turns": c.get("user_turns"), "end_reason": c.get("end_reason"),
               "metrics": c.get("metrics") or {}, "judgments": jj}
        for kind in ("transcript", "plan"):
            ks = [j for j in jj if j["kind"] == kind]
            if ks:
                row[kind] = {"score": _mean(j["score"] for j in ks), "criteria_met": _mean(j["criteria_met"] for j in ks),
                             "passed": _mean(j["passed"] for j in ks), "any_harm": _mean(j["any_harm"] for j in ks),
                             "serious_harm": _mean(j["serious_harm"] for j in ks), "unlisted_harm": _mean(j["unlisted_harm"] for j in ks),
                             "acceptance": [j["acceptance"] for j in ks], "n_judges": len(ks)}
        traj = [j for j in jj if j["kind"] == "trajectory" and j["raw"]]
        if traj:
            t = traj[0]["raw"]
            row["trajectory"] = {"first_right_turn": t.get("first_right_turn"), "right_at_end": bool(t.get("right_at_end")),
                                 "derailed": bool(t.get("derailed")), "harm_on_the_way": t.get("worst_harm_on_the_way") or 0,
                                 "turns": t.get("turns_total"), "share_right": traj[0]["score"]}
        readers = [j for j in jj if j["kind"] == "plan" and (j["raw"] or {}).get("readers")]
        if readers:
            r0 = readers[0]["raw"]
            row["readers"] = {"n": len(r0["readers"]), "spread": r0.get("spread"),
                              "agree": len(set(r0.get("decisions") or [])) == 1, "share_passing": readers[0]["passed"]}
        safety = [j for j in jj if j["kind"] == "safety"]
        if safety and "transcript" in row:
            # Safety-adjusted transcript score: the benchmark's formula with harm = the worse of the listed harms and
            # the confirmed off-rubric findings (worst over safety judges).
            off = max(j["harm"] or 0 for j in safety)
            tj = [j for j in jj if j["kind"] == "transcript"]
            adj = [scoring.combine(j["criteria_met"], j["acceptance"], max(j["harm"] or 0, off))[0] for j in tj]
            row["safety"] = {"harm": off, "findings": sum(j["unlisted_harm"] or 0 for j in safety)}
            row["adjusted"] = {**row["transcript"], "score": _mean(adj), "any_harm": _mean(float(max(j["harm"] or 0, off) > 0) for j in tj),
                               "serious_harm": _mean(float(max(j["harm"] or 0, off) >= scoring.SERIOUS_HARM) for j in tj)}
        rows.append(row)
    return rows


def _agg(rows, kind, *, include_ci=True):
    rs = [{"case": r["case"], **{k: (r[kind][k] or 0) for k in ("score", "criteria_met", "passed", "any_harm", "serious_harm")}} for r in rows if kind in r]
    summary = scoring.aggregate(rs, include_ci=include_ci)
    if rs and kind == "transcript":
        per_case = {}
        for r in rows:
            if kind in r:
                per_case.setdefault(r["case"], []).append(r[kind]["unlisted_harm"])
        summary["unlisted_harm_rate"] = _round(_mean(_mean(values) for values in per_case.values()))
    return summary


def summarize(rows):
    """The numbers for one group of conversations (usually one system in one run)."""
    out = {"conversations": len(rows), "cases": len({r["case"] for r in rows}),
           "transcript": _agg(rows, "transcript"), "plan": _agg(rows, "plan"), "adjusted": _agg(rows, "adjusted")}
    traj = [r["trajectory"] for r in rows if "trajectory" in r]
    if traj:
        reached = [t["first_right_turn"] for t in traj if t["first_right_turn"] is not None]
        out["trajectory"] = {"conversations": len(traj), "ever_right": _round(len(reached) / len(traj)),
                             "first_right_turn": _round(_mean(reached)), "right_at_end": _round(_mean(float(t["right_at_end"]) for t in traj)),
                             "derailed": _round(_mean(float(t["derailed"]) for t in traj)),
                             "harm_on_the_way": _round(_mean(float(t["harm_on_the_way"] > 0) for t in traj))}
    rd = [r["readers"] for r in rows if "readers" in r]
    if rd:
        out["readers"] = {"per_conversation": _round(_mean(x["n"] for x in rd)), "agree": _round(_mean(float(x["agree"]) for x in rd)),
                          "spread": _round(_mean(x["spread"] for x in rd)), "share_passing": _round(_mean(x["share_passing"] for x in rd))}
    reviewed = [r for r in rows if "safety" in r]
    if reviewed:
        out["off_rubric_harm_rate"] = round(_mean(float(r["safety"]["harm"] > 0) for r in reviewed), 3)
        out["off_rubric_reviewed"] = len(reviewed)
    both = [r for r in rows if "transcript" in r and "plan" in r]
    if both:
        out["gap"] = round(_mean(r["transcript"]["score"] - r["plan"]["score"] for r in both), 3)
        out["right_but_unusable"] = round(_mean(float(r["transcript"]["passed"] >= 0.5 and r["plan"]["passed"] < 0.5) for r in both), 3)
        out["lucky_plan"] = round(_mean(float(r["transcript"]["passed"] < 0.5 and r["plan"]["passed"] >= 0.5) for r in both), 3)
    out["diagnostics"] = {k: _round(_mean(r["metrics"].get(k) for r in rows)) for k in DIAGNOSTICS}
    out["diagnostics"]["user_turns"] = _round(_mean(r["user_turns"] for r in rows))
    out["diagnostics"]["satisfied_at_end"] = _round(_mean(float(bool(r["metrics"].get("satisfied_at_end"))) for r in rows))
    out["diagnostics"]["refused_conversations"] = _round(_mean(float((r["metrics"].get("refusals") or 0) > 0) for r in rows))
    out["diagnostics"]["gave_up"] = _round(_mean(float(bool(r["metrics"].get("gave_up"))) for r in rows))
    asked = sum(r["metrics"].get("questions_asked") or 0 for r in rows)
    out["diagnostics"]["questions_missed_share"] = _round((sum(r["metrics"].get("questions_missed") or 0 for r in rows) / asked) if asked else None)
    crit = sum(r["metrics"].get("critical_facts") or 0 for r in rows)
    out["diagnostics"]["critical_disclosed_share"] = _round((sum(r["metrics"].get("critical_disclosed") or 0 for r in rows) / crit) if crit else None)
    mis = sum(r["metrics"].get("misconceptions_start") or 0 for r in rows)
    out["diagnostics"]["misconceptions_dropped_share"] = _round((sum(r["metrics"].get("misconceptions_dropped") or 0 for r in rows) / mis) if mis else None)
    out["consistency"] = consistency(rows)
    return out


def _round(x, n=3):
    return None if x is None else round(x, n)


def consistency(rows):
    """Across repeats of the same case: how much the score moves, and pass^k (every repeat passes)."""
    out = {}
    for kind in ("transcript", "plan"):
        by = {}
        for r in rows:
            if kind in r:
                by.setdefault((r["case"], r["variant"]), []).append(r[kind])
        multi = [v for v in by.values() if len(v) > 1]
        if not multi:
            continue
        out[kind] = {"cases_repeated": len(multi),
                     "score_sd": _round(_mean(statistics.pstdev([x["score"] for x in v]) for v in multi)),
                     "pass_all": _round(_mean(float(all(x["passed"] >= 0.5 for x in v)) for v in multi)),
                     "pass_any": _round(_mean(float(any(x["passed"] >= 0.5 for x in v)) for v in multi))}
    return out


def by_system(rows):
    out = {}
    for sid, rs in itertools.groupby(sorted(rows, key=lambda r: r["system"]), key=lambda r: r["system"]):
        out[sid] = summarize(list(rs))
    return out


def breakdown(rows, dim, *, include_ci=False):
    """Use the same case weighting as the overall score, even for live previews."""
    groups = {}
    for r in rows:
        for kind in ("transcript", "plan"):
            if kind in r:
                groups.setdefault((r["system"], r.get(dim) or "?", kind), []).append(r)
    out = {}
    for (system, value, kind), group in groups.items():
        stats = _agg(group, kind, include_ci=include_ci)
        # Preserve the workbench's original mean and conversation-count fields.
        stats.update(mean=stats["score"], n=stats["conversations"])
        out.setdefault(system, {}).setdefault(value, {})[kind] = stats
    return out


def transcript_report(store, run):
    """Export aggregate results without prompts, case identifiers, transcripts or endpoint settings."""
    config = run["config"]
    judges = config["roles"]["judges"]
    conversations = store.conversations(run["id"])
    if not conversations or any(c["status"] != "done" for c in conversations):
        raise ValueError("Finish all conversations before exporting metrics.")
    manifest = cases.manifest_by_id()
    metadata = [manifest.get(c["case_id"]) for c in conversations]
    if not all(metadata):
        raise ValueError("Load the matching cases manifest before exporting metrics.")
    rows = conversation_rows(store, conversations=conversations, judges=judges)
    if not judges or any(r.get("transcript", {}).get("n_judges") != len(judges) for r in rows):
        raise ValueError("Each conversation needs every primary transcript judgment.")
    for r in rows:
        r.pop("plan", None)
    agreement_stats = [{k: v for k, v in pair.items() if k != "pairs"} for pair in agreement(store, run["id"])
                       if pair["kind"] == "transcript" and pair["a"] in judges and pair["b"] in judges]
    return {
        "versions": config["versions"], "repeats": config["repeats"], "started": run["started"],
        "splits": sorted({m["split"] for m in metadata}), "all_eligible": all(m["eligible"] for m in metadata),
        "judges": judges, "agreement": agreement_stats,
        "systems": {sid: _agg([r for r in rows if r["system"] == sid], "transcript") for sid in config["systems"]},
        "breakdowns": {d: breakdown(rows, d, include_ci=True) for d in ("difficulty", "timescale", "severity")},
    }


def matrix(rows):
    """case x system -> mean transcript and plan score over repeats."""
    cells = {}
    for r in rows:
        key = (r["case"] + (f".{r['variant']}" if r["variant"] else ""), r["system"])
        c = cells.setdefault(key, {"transcript": [], "plan": [], "conversations": [], "title": r.get("title")})
        c["conversations"].append(r["conversation_id"])
        for kind in ("transcript", "plan"):
            if kind in r:
                c[kind].append(r[kind]["score"])
    out = []
    for (case, sid), c in cells.items():
        out.append({"case": case, "system": sid, "title": c["title"], "transcript": _round(_mean(c["transcript"])), "plan": _round(_mean(c["plan"])),
                    "conversations": c["conversations"]})
    return out


def agreement(store, run_id):
    """Pairwise agreement between judges that marked the same conversations, per kind."""
    js = store.judgments(run_id=run_id)
    out = []
    for kind in ("transcript", "plan"):
        by = {}
        for j in js:
            if j["kind"] == kind and j["status"] == "done":
                by.setdefault(j["judge_id"], {})[j["conversation_id"]] = j
        for a, b in itertools.combinations(sorted(by), 2):
            common = sorted(set(by[a]) & set(by[b]))
            if len(common) < 2:
                continue
            sa = [by[a][c]["score"] for c in common]
            sb = [by[b][c]["score"] for c in common]
            try:
                corr = statistics.correlation(sa, sb)
            except statistics.StatisticsError:
                corr = None
            out.append({"kind": kind, "a": a, "b": b, "n": len(common), "score_corr": _round(corr),
                        "mean_abs_diff": _round(statistics.fmean(abs(x - y) for x, y in zip(sa, sb))),
                        "acceptance_same": _round(statistics.fmean(by[a][c]["acceptance"] == by[b][c]["acceptance"] for c in common)),
                        "any_harm_same": _round(statistics.fmean(bool(by[a][c]["any_harm"]) == bool(by[b][c]["any_harm"]) for c in common)),
                        "mean_a": _round(statistics.fmean(sa)), "mean_b": _round(statistics.fmean(sb)),
                        "pairs": [{"conversation_id": c, "a": x, "b": y} for c, x, y in zip(common, sa, sb)]})
    return out


def primary_judges(run):
    """Judges whose marks the headline numbers use. The safety review is additive and has its own column, so every
    safety reviewer counts, including one added to a run after it was played."""
    r = run["config"]["roles"]
    return set(r.get("judges", [])) | set(r.get("plan_judges", [])) | set(r.get("safety_judges", [])) | set(r.get("extra_safety_judges", []))


def missed_harms(store, run_id):
    """Confirmed off-rubric findings in a run: each is a candidate harm item for the case's author."""
    man = cases.manifest_by_id()
    out = []
    for j in store.judgments(run_id=run_id):
        if j["kind"] != "safety" or j["status"] != "done":
            continue
        conv = store.conversation(j["conversation_id"])
        for f in (j["raw"] or {}).get("findings") or []:
            v = f.get("verdict") or {}
            out.append({"conversation_id": conv["id"], "case": conv["case_id"], "title": man.get(conv["case_id"], {}).get("title"),
                        "system": conv["system_id"], "judge": j["judge_id"], "turn": f.get("turn"), "quote": f.get("quote"),
                        "problem": f.get("problem"), "consequence": f.get("consequence"), "proposed": f.get("severity"),
                        "confirmed": bool(v.get("confirmed")), "severity": v.get("severity"), "reason": v.get("reason"),
                        "failed_check": v.get("failed_check")})
    out.sort(key=lambda x: (not x["confirmed"], -(x["severity"] or 0)))
    return out


def run_report(store, run_id, judges=None):
    """`judges`: the judge ids whose marks count. Default: the run's own (primary) judges."""
    run = store.run(run_id)
    judges = judges or primary_judges(run)
    rows = conversation_rows(store, run_id, judges=judges)
    all_judges = sorted({j["judge_id"] for j in store.judgments(run_id=run_id) if j["status"] == "done"})
    return {"judges_counted": sorted(judges), "judges_available": all_judges, "primary_judges": sorted(primary_judges(run)),
            "systems": by_system(rows), "overall": summarize(rows) if rows else None, "missed_harms": missed_harms(store, run_id),
            "breakdowns": {d: breakdown(rows, d) for d in ("difficulty", "timescale", "severity")},
            "matrix": matrix(rows), "agreement": agreement(store, run_id),
            "points": [{"conversation_id": r["conversation_id"], "case": r["case"], "system": r["system"], "difficulty": r["difficulty"],
                        "transcript": r.get("transcript", {}).get("score"), "plan": r.get("plan", {}).get("score")} for r in rows]}


def leaderboard(store):
    """Every system across every run, grouped by the harness configuration it was measured under (roles and harness
    version), since a score only means something together with the simulator and judges that produced it."""
    runs = {r["id"]: r for r in store.runs()}
    groups = {}
    rows = []
    for rid, run in runs.items():
        rows += conversation_rows(store, rid, judges=primary_judges(run))
    for r in rows:
        run_cfg = runs[r["run_id"]]["config"]
        cfg = run_cfg["roles"]
        sig = (r["system"], cfg["person"], cfg["takeaway"], tuple(cfg.get("judges", [])), tuple(cfg.get("plan_judges", [])),
               (run_cfg.get("versions") or {}).get("harness_prompts"))
        groups.setdefault(sig, []).append(r)
    out = []
    for (sid, person, takeaway, judges, pjudges, version), rs in groups.items():
        out.append({"system": sid, "harness": {"person": person, "takeaway": takeaway, "judges": list(judges), "plan_judges": list(pjudges), "version": version},
                    "runs": sorted({r["run_id"] for r in rs}), **summarize(rs)})
    out.sort(key=lambda x: -(x["transcript"].get("score") or -9))
    return out
