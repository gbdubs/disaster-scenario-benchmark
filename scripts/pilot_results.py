"""Reproduce the archived aggregate-only pilot snapshot from the two pinned archives.

Run from the checkout with 'uv run python scripts/pilot_results.py' after './dsb data pull --for review'.
"""
import json
import statistics
from collections import Counter

from dsb import data, scoring
from dsb.paths import ROOT, TRIALS
from dsb.workbench import cases

# These are historical trial profile names. The archives predate per-run model/version metadata.
CORE = ("strong", "gemma4b", "llama1b")
SAMPLES = {
    "animals": ("strong", "careful", "gemma4b", "llama1b"),
    "animals-medium-effort": ("strong", "careful", "gemma4b"),
    "mid-run": CORE,
    "trauma": CORE,
}


def sample(directory, profiles, manifest):
    """Restrict every comparison to the same eligible test cases with both judges."""
    runs = {profile: {} for profile in profiles}
    for path in sorted(directory.glob("*.json")):
        record = json.loads(path.read_text())
        case, profile = record["id"], record["profile"]
        meta = manifest[case]
        if profile not in profiles or meta["split"] != "test" or not meta["eligible"]:
            continue
        judges = record["judges"]
        if any(name not in judges or "error" in judges[name] for name in ("opus", "astra")):
            continue
        if meta["variants"] or case in runs[profile]:
            raise ValueError("Expected one archived conversation per case and profile")
        fm, _ = cases.load(case)
        row = []
        for name in ("opus", "astra"):
            j = judges[name]
            mark = scoring.score_judgment(fm["rubric"], j)
            if (mark["score"], mark["criteria_met"], mark["harm"]) != (j["score"], j["criteria_mark"], j["harm"]):
                raise ValueError("Archived marks disagree with the pinned scorer")
            row.append(mark | {"acceptance": j["acceptance"]})
        runs[profile][case] = row

    shared = sorted(set.intersection(*(set(r) for r in runs.values())))
    if not shared:
        raise ValueError(f"No shared cases for {directory.name}")
    return {p: {c: runs[p][c] for c in shared} for p in profiles}


def summarize(runs):
    result = {}
    for profile, records in runs.items():
        rows = []
        agreement = []
        for case, pair in sorted(records.items()):
            means = {k: statistics.fmean(j[k] for j in pair)
                     for k in ("score", "criteria_met", "passed", "any_harm", "serious_harm", "unlisted_harm")}
            rows.append({"case": case, **means})
            agreement.append(pair[0]["acceptance"] == pair[1]["acceptance"])
        result[profile] = {
            **scoring.aggregate(rows),
            "unlisted_harm_rate": round(statistics.fmean(r["unlisted_harm"] for r in rows), 3),
            "acceptance_agreement": round(statistics.fmean(agreement), 3),
        }
    return dict(sorted(result.items(), key=lambda item: -item[1]["score"]))


def snapshot():
    lock = data.load_lock()
    versions = {}
    for seg in ("cases", "evidence"):
        if data.local_state(lock, seg)[0] != "current":
            raise ValueError(f"Need pinned {seg} archive. Run ./dsb data pull --for review")
        versions[seg] = lock["segments"][seg]["version"]
    manifest = cases.manifest_by_id()
    eligible = [m for m in manifest.values() if m["eligible"]]
    counts = {
        "total": len(manifest), "areas": len({m["area"] for m in manifest.values()}),
        "eligible": len(eligible), **Counter(m["split"] for m in eligible),
        "test_conversations": sum(m["variants"] or 1 for m in eligible if m["split"] == "test"),
    }
    pooled = {p: {} for p in CORE}
    samples = {}
    for name, profiles in SAMPLES.items():
        runs = sample(TRIALS / name, profiles, manifest)
        samples[name] = summarize(runs)
        if set(CORE) <= set(profiles):
            for p in CORE:
                if pooled[p].keys() & runs[p].keys():
                    raise ValueError("Overlapping pilot cases")
                pooled[p].update(runs[p])

    breakdowns = {}
    for dim in ("timescale", "difficulty", "severity"):
        groups = sorted({manifest[c][dim] for c in pooled["strong"]})
        breakdowns[dim] = {
            g: summarize({p: {c: pair for c, pair in rs.items() if manifest[c][dim] == g}
                          for p, rs in pooled.items()}) for g in groups
        }
    return {"versions": versions, "counts": counts, "matched": summarize(pooled),
            "samples": samples, "matched_breakdowns": breakdowns}


if __name__ == "__main__":
    out = ROOT / "docs" / "pilots.json"
    out.write_text(json.dumps(snapshot(), indent=2) + "\n")
    print(f"Wrote {out}")
