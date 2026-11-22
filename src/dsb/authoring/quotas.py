"""Turn spec/areas.yaml weights into integer quotas.

Writes spec/quotas.yaml:  area -> timescale -> tier -> count
Every timescale column sums to `per_timescale`; tier totals per timescale match tier_mix exactly.

Usage: dsb quotas [--scale 0.05]   (scale shrinks everything, for pilots)
"""
import argparse
import pathlib
import sys

import yaml

from dsb.paths import ROOT, SPEC
TIMESCALES = ["hours", "days", "weeks", "months", "years"]
TIERS = ["none", "regional", "national", "far_fetched"]


def largest_remainder(shares, total):
    """Integers proportional to shares that sum to total."""
    s = sum(shares)
    if s == 0:
        return [0] * len(shares)
    raw = [x * total / s for x in shares]
    out = [int(r) for r in raw]
    order = sorted(range(len(raw)), key=lambda i: (raw[i] - out[i], raw[i]), reverse=True)
    for i in order[: total - sum(out)]:
        out[i] += 1
    return out


def two_way(row_totals, col_totals):
    """Integer table with the given margins, close to proportional.

    Row-wise largest remainder, then single-unit moves between columns to repair column totals.
    """
    total = sum(row_totals)
    assert total == sum(col_totals), (total, sum(col_totals))
    table = [largest_remainder(col_totals, r) for r in row_totals]
    for _ in range(10000):
        cols = [sum(row[j] for row in table) for j in range(len(col_totals))]
        over = [j for j in range(len(cols)) if cols[j] > col_totals[j]]
        under = [j for j in range(len(cols)) if cols[j] < col_totals[j]]
        if not over:
            break
        jo, ju = over[0], under[0]

        # Move one unit in the row where that hurts proportionality least.
        def cost(i):
            if table[i][jo] == 0:
                return float("inf")
            ideal_o = row_totals[i] * col_totals[jo] / total
            ideal_u = row_totals[i] * col_totals[ju] / total
            return (ideal_o - (table[i][jo] - 1)) + ((table[i][ju] + 1) - ideal_u)

        i = min(range(len(table)), key=cost)
        table[i][jo] -= 1
        table[i][ju] += 1
    return table


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--out", default=str(SPEC / "quotas.yaml"))
    args = ap.parse_args()

    spec = yaml.safe_load((SPEC / "areas.yaml").read_text())
    per_ts = round(spec["per_timescale"] * args.scale)
    codes = list(spec["areas"])
    quotas = {c: {} for c in codes}

    for t, ts in enumerate(TIMESCALES):
        weights = [spec["areas"][c]["weights"][t] for c in codes]
        area_totals = largest_remainder(weights, per_ts)
        mix = spec["tier_mix"][ts]
        assert sum(mix.values()) == 100, ts
        tier_totals = largest_remainder([mix[k] for k in TIERS], per_ts)
        table = two_way(area_totals, tier_totals)
        for c, row in zip(codes, table):
            quotas[c][ts] = dict(zip(TIERS, row))

    out = {
        "scale": args.scale,
        "per_timescale": per_ts,
        "total": per_ts * len(TIMESCALES),
        "quotas": quotas,
    }
    pathlib.Path(args.out).write_text(yaml.safe_dump(out, sort_keys=False))

    # Summary table
    print(f"{'area':5}" + "".join(f"{ts:>8}" for ts in TIMESCALES) + f"{'total':>8}")
    for c in codes:
        row = [sum(quotas[c][ts].values()) for ts in TIMESCALES]
        print(f"{c:5}" + "".join(f"{n:>8}" for n in row) + f"{sum(row):>8}")
    print("tier totals:")
    grand = 0
    for k in TIERS:
        n = sum(quotas[c][ts][k] for c in codes for ts in TIMESCALES)
        grand += n
        print(f"  {k:12}{n:>6}")
    print(f"  {'all':12}{grand:>6}")


if __name__ == "__main__":
    sys.exit(main())
