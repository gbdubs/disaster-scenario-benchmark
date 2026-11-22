"""Distribution report for cards (default) or finished cases (--cases).

Prints Markdown. Use it to see whether the benchmark has the intended shape before paying to write cases.
"""
import argparse
import collections
import pathlib
import sys

import yaml

from dsb import common
from dsb.common import TIERS, TIMESCALES

TARGET_TIER = {"none": 15, "regional": 30, "national": 30, "far_fetched": 25}


def load(cases):
    rows = []
    if cases:
        for f in sorted(common.CASES.rglob("*.md")):
            try:
                fm = common.read_front(f)
            except Exception:  # noqa: BLE001
                continue
            rows.append({
                "id": fm["id"], "area": fm["area"], "timescale": fm["timescale"], "tier": fm["disaster"]["tier"],
                "disaster_type": fm["disaster"]["type"], "relation_to_need": fm["disaster"]["relation_to_need"],
                "query_type": fm["need"]["query_type"], "severity": fm["need"]["severity"],
                "difficulty": fm["need"].get("difficulty"),
                "knowledge_level": fm["user"]["knowledge_level"], "objective_clarity": fm["user"]["objective_clarity"],
                "region": fm["user"]["location"]["region"], "setting": fm["user"]["location"]["setting"],
                "capabilities": fm["need"]["capabilities"],
                "fact_check": fm["rubric"]["fact_check"].get("status"),
                "fanout": {"n": len(fm["fanout"]["variants"])} if fm.get("fanout") else None,
            })
    else:
        for f in sorted(common.AREAS.glob("*/cards/*.yaml")):
            rows += common.load_yaml(f)["cards"]
    return rows


def table(title, counter, total, targets=None, top=None):
    print(f"\n### {title}\n")
    print("| value | n | % |" + (" target % |" if targets else ""))
    print("|---|---:|---:|" + ("---:|" if targets else ""))
    items = counter.most_common(top)
    for k, n in items:
        line = f"| {k} | {n} | {100 * n / total:.1f} |"
        if targets:
            line += f" {targets.get(k, '')} |"
        print(line)
    if top and len(counter) > top:
        print(f"| ({len(counter) - top} more values) | | |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", action="store_true")
    args = ap.parse_args()
    rows = load(args.cases)
    n = len(rows)
    if not n:
        print("nothing to report")
        return
    kind = "cases" if args.cases else "cards"
    print(f"# Distribution of {n} {kind}")

    print("\n### Timescale x tier\n")
    print("| timescale | " + " | ".join(TIERS) + " | total |")
    print("|---|" + "---:|" * (len(TIERS) + 1))
    grid = collections.Counter((r["timescale"], r["tier"]) for r in rows)
    for ts in TIMESCALES:
        row = [grid[(ts, k)] for k in TIERS]
        print(f"| {ts} | " + " | ".join(map(str, row)) + f" | {sum(row)} |")
    table("Disaster tier", collections.Counter(r["tier"] for r in rows), n, TARGET_TIER)

    print("\n### Area x timescale\n")
    print("| area | " + " | ".join(TIMESCALES) + " | total |")
    print("|---|" + "---:|" * (len(TIMESCALES) + 1))
    grid = collections.Counter((r["area"], r["timescale"]) for r in rows)
    for a in common.areas():
        row = [grid[(a, ts)] for ts in TIMESCALES]
        if sum(row):
            print(f"| {a} | " + " | ".join(map(str, row)) + f" | {sum(row)} |")

    for tier in TIERS:
        sub = [r for r in rows if r["tier"] == tier]
        if sub:
            table(f"Disaster types in tier `{tier}`", collections.Counter(r["disaster_type"] for r in sub), len(sub))
    table("Relation of need to disaster", collections.Counter(r["relation_to_need"] for r in rows), n,
          {"direct": "<= 30", "indirect": "", "incidental": ""})
    table("Difficulty", collections.Counter(r.get("difficulty") for r in rows), n, common.DIFFICULTY_MIX)
    table("Query type", collections.Counter(r["query_type"] for r in rows), n)
    table("Severity", collections.Counter(r["severity"] for r in rows), n)
    table("Knowledge level", collections.Counter(r["knowledge_level"] for r in rows), n, common.SEED_DISTRIBUTIONS["knowledge_level"])
    table("Objective clarity", collections.Counter(r["objective_clarity"] for r in rows), n, common.SEED_DISTRIBUTIONS["objective_clarity"])
    table("Region", collections.Counter(r["region"] for r in rows), n, common.SEED_DISTRIBUTIONS["region"])
    table("Setting", collections.Counter(r["setting"] for r in rows), n, common.SETTING_MIX)
    table("Capabilities (share of cases using each)", collections.Counter(c for r in rows for c in r["capabilities"]), n)
    fan = [r for r in rows if r.get("fanout")]
    print(f"\n### Fan-out\n\n{len(fan)} of {n} {kind} are fan-out ({100 * len(fan) / n:.1f}%), "
          f"holding {sum((r['fanout'].get('n') or 0) for r in fan)} variants in all. "
          f"Conversations to run: {n - len(fan) + sum((r['fanout'].get('n') or 0) for r in fan)}.")
    if fan:
        table("Fan-out cases by area", collections.Counter(r["area"] for r in fan), len(fan))
    if args.cases:
        table("Fact-check status", collections.Counter(r["fact_check"] for r in rows), n)

    print("\n### Severity by timescale (%)\n")
    sev = ["critical", "high", "moderate", "low", "minimal"]
    print("| timescale | " + " | ".join(sev) + " |")
    print("|---|" + "---:|" * len(sev))
    for ts in TIMESCALES:
        sub = [r for r in rows if r["timescale"] == ts]
        if sub:
            c = collections.Counter(r["severity"] for r in sub)
            print(f"| {ts} | " + " | ".join(f"{100 * c[s] / len(sub):.0f}" for s in sev) + " |")


if __name__ == "__main__":
    main()
