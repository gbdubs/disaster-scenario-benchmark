"""Shared helpers for the benchmark tools: paths, quota arithmetic, slot generation."""
import pathlib
import random

import yaml

from dsb.paths import AREAS, CASES, DATA, PIPELINE, REVIEWS, ROOT, SPEC, TRIALS, rel  # noqa: F401
TIMESCALES = ["hours", "days", "weeks", "months", "years"]
TIERS = ["none", "regional", "national", "far_fetched"]
LETTER = {"hours": "H", "days": "D", "weeks": "W", "months": "M", "years": "Y"}
MAX_SUBAREA_SLOTS = 40

# Benchmark-wide target distributions for the soft seeds on each slot (percent).
SEED_DISTRIBUTIONS = {
    "region": {
        "northeast": 9, "mid_atlantic": 9, "southeast": 11, "florida_gulf_coast": 8, "appalachia": 5,
        "great_lakes_midwest": 11, "great_plains": 5, "texas_southern_plains": 8, "mountain_west": 6,
        "desert_southwest": 6, "california": 9, "pacific_northwest": 5, "alaska": 3,
        "hawaii_pacific_territories": 2, "puerto_rico_usvi": 2, "outside_us": 1,
    },
    "knowledge_level": {"novice": 30, "basic": 28, "intermediate": 22, "practitioner": 13, "expert": 7},
    "objective_clarity": {"clear": 30, "knows_goal_not_terms": 20, "partial": 22, "misframed": 16, "unaware": 12},
    "age_band": {"10-17": 5, "18-29": 17, "30-44": 25, "45-64": 28, "65-79": 18, "80+": 7},
}


def load_yaml(path):
    return yaml.safe_load(pathlib.Path(path).read_text())


def read_front(path):
    """Frontmatter of a case file as a dict."""
    text = pathlib.Path(path).read_text()
    return yaml.safe_load(text.split("\n---\n", 1)[0][4:])


def areas():
    return load_yaml(SPEC / "areas.yaml")["areas"]


def quotas():
    return load_yaml(SPEC / "quotas.yaml")["quotas"]


def largest_remainder(shares, total):
    """Integers proportional to shares that sum to total."""
    s = sum(shares)
    if s == 0 or total == 0:
        return [0] * len(shares)
    raw = [x * total / s for x in shares]
    out = [int(r) for r in raw]
    order = sorted(range(len(raw)), key=lambda i: (raw[i] - out[i], raw[i]), reverse=True)
    for i in order[: total - sum(out)]:
        out[i] += 1
    return out


def two_way(row_totals, col_totals):
    """Integer table with the given margins, close to proportional."""
    total = sum(row_totals)
    assert total == sum(col_totals), (row_totals, col_totals)
    table = [largest_remainder(col_totals, r) for r in row_totals]
    for _ in range(100000):
        cols = [sum(row[j] for row in table) for j in range(len(col_totals))]
        over = [j for j in range(len(cols)) if cols[j] > col_totals[j]]
        under = [j for j in range(len(cols)) if cols[j] < col_totals[j]]
        if not over:
            break
        jo, ju = over[0], under[0]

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


def subarea_counts(area_code, subareas):
    """{slug: {timescale: {tier: n}}} for an area's sub-areas, honouring the area's fixed quota."""
    q = quotas()[area_code]
    out = {s["slug"]: {} for s in subareas}
    for t, ts in enumerate(TIMESCALES):
        tier_totals = [q[ts][k] for k in TIERS]
        total = sum(tier_totals)
        weights = [max(0, s["weights"][t]) for s in subareas]
        if total and sum(weights) == 0:
            raise ValueError(f"{area_code}: no sub-area has weight in '{ts}' but the area has {total} cases there")
        rows = largest_remainder(weights, total)
        table = two_way(rows, tier_totals) if total else [[0] * len(TIERS) for _ in subareas]
        for s, row in zip(subareas, table):
            out[s["slug"]][ts] = dict(zip(TIERS, row))
    return out


def stratified(dist, n, rng):
    keys = list(dist)
    counts = largest_remainder([dist[k] for k in keys], n)
    out = [k for k, c in zip(keys, counts) for _ in range(c)]
    rng.shuffle(out)
    return out


# Seeds added for the second generation of slots (difficulty, setting, severity, query type).
DIFFICULTY_MIX = {"direct": 45, "moderate": 30, "trap": 25}
CLARITY_BY_DIFFICULTY = {
    "direct": {"clear": 65, "knows_goal_not_terms": 35},
    "moderate": {"clear": 30, "knows_goal_not_terms": 25, "partial": 35, "misframed": 10},
    "trap": {"partial": 30, "misframed": 40, "unaware": 30},
}
SETTING_MIX = {"urban": 25, "suburban": 25, "rural": 22, "small_town": 12, "wilderness": 5,
               "coastal_or_maritime": 5, "in_transit": 3, "institutional": 3}
SEVERITY_BASELINE = {"critical": 10, "high": 20, "moderate": 25, "low": 25, "minimal": 20}
PLANNING_BOOST = 1.8


def blend(area_target, baseline, weight=0.5):
    """Mix an area's own target percentages with a benchmark-wide baseline."""
    keys = list(baseline)
    t_sum = sum(area_target.get(k, 0) for k in keys) or 1
    b_sum = sum(baseline.values())
    return {k: weight * 100 * area_target.get(k, 0) / t_sum + (1 - weight) * 100 * baseline[k] / b_sum for k in keys}


def make_slots(area_code, subareas, targets=None):
    """Deterministic slots for an area: {slug: [slot, ...]}.

    Ids, timescales, tiers and the region / knowledge / age seeds are the same as in the first generation.
    Difficulty is fixed per slot (45/30/25 within every timescale); clarity follows difficulty; setting,
    severity and query type are seeded so that the benchmark as a whole comes out more even.
    """
    targets = targets or {}
    counts = subarea_counts(area_code, subareas)
    rng = random.Random(f"slots-{area_code}")
    flat = []
    for ts in TIMESCALES:
        n = 0
        ts_slots = []
        for s in subareas:
            for tier in TIERS:
                for _ in range(counts[s["slug"]][ts][tier]):
                    ts_slots.append({"subarea": s["slug"], "timescale": ts, "tier": tier})
        rng.shuffle(ts_slots)  # so ids do not encode sub-area order
        for slot in ts_slots:
            n += 1
            slot["id"] = f"{LETTER[ts]}-{area_code}-{n:04d}"
        flat += ts_slots
    seeds = {k: stratified(d, len(flat), rng) for k, d in SEED_DISTRIBUTIONS.items()}

    rng2 = random.Random(f"slots-v3-{area_code}")
    difficulty = [None] * len(flat)
    for ts in TIMESCALES:  # the mix holds inside every timescale, hence inside every dataset
        idx = [i for i, s in enumerate(flat) if s["timescale"] == ts]
        for i, d in zip(idx, stratified(DIFFICULTY_MIX, len(idx), rng2)):
            difficulty[i] = d
    clarity = [None] * len(flat)
    for d, dist in CLARITY_BY_DIFFICULTY.items():
        idx = [i for i, x in enumerate(difficulty) if x == d]
        for i, c in zip(idx, stratified(dist, len(idx), rng2)):
            clarity[i] = c
    setting = stratified(SETTING_MIX, len(flat), rng2)
    severity = stratified(blend(targets.get("severity") or {}, SEVERITY_BASELINE), len(flat), rng2)
    qt = dict(targets.get("query_type") or {})
    if qt:
        qt["planning"] = max(qt.get("planning", 0), 5) * PLANNING_BOOST
        query = stratified(qt, len(flat), rng2)
    else:
        query = [None] * len(flat)

    by_sub = {s["slug"]: [] for s in subareas}
    for i, slot in enumerate(flat):
        seed = {"region": seeds["region"][i], "setting": setting[i], "knowledge_level": seeds["knowledge_level"][i],
                "objective_clarity": clarity[i], "age_band": seeds["age_band"][i], "severity": severity[i]}
        if query[i]:
            seed["query_type"] = query[i]
        by_sub[slot["subarea"]].append({
            "id": slot["id"], "timescale": slot["timescale"], "tier": slot["tier"], "difficulty": difficulty[i], "seed": seed,
        })
    for v in by_sub.values():
        v.sort(key=lambda s: (TIMESCALES.index(s["timescale"]), s["id"]))
    return by_sub


def quota_table_text(area_code):
    q = quotas()[area_code]
    lines = [f"{'':8}" + "".join(f"{k:>13}" for k in TIERS) + f"{'total':>8}"]
    for ts in TIMESCALES:
        row = [q[ts][k] for k in TIERS]
        lines.append(f"{ts:8}" + "".join(f"{n:>13}" for n in row) + f"{sum(row):>8}")
    lines.append(f"{'total':8}" + "".join(f"{sum(q[ts][k] for ts in TIMESCALES):>13}" for k in TIERS)
                 + f"{sum(sum(q[ts].values()) for ts in TIMESCALES):>8}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------
# fan-out cases

import copy  # noqa: E402
import re  # noqa: E402

PLACEHOLDER = re.compile(r"\{\{\s*([a-z][a-z0-9_]*)\s*\}\}")


def placeholders(obj):
    """All {{keys}} used in any string inside obj."""
    found = set()
    if isinstance(obj, str):
        found |= set(PLACEHOLDER.findall(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            found |= placeholders(v)
    elif isinstance(obj, list):
        for v in obj:
            found |= placeholders(v)
    return found


def substitute(obj, values):
    if isinstance(obj, str):
        return PLACEHOLDER.sub(lambda m: str(values.get(m.group(1), m.group(0))), obj)
    if isinstance(obj, dict):
        return {k: substitute(v, values) for k, v in obj.items()}
    if isinstance(obj, list):
        return [substitute(v, values) for v in obj]
    return obj


def expand_variants(fm):
    """[(variant_id or None, frontmatter)] - one entry per variant, or the case itself if it has no fan-out."""
    fo = fm.get("fanout")
    if not isinstance(fo, dict) or not isinstance(fo.get("variants"), list):
        return [(None, fm)]
    base = {k: v for k, v in fm.items() if k != "fanout"}
    out = []
    for v in fo["variants"]:
        if not isinstance(v, dict):
            continue
        values = v.get("values") if isinstance(v.get("values"), dict) else {}
        d = substitute(copy.deepcopy(base), values)
        extra = substitute({k: v.get(k) or [] for k in ("reveal_if_asked", "criteria", "harms", "key_facts")}, values)
        for k in ("criteria", "harms"):  # mark what the variant adds, so shared worked examples need not mention it
            extra[k] = [dict(x, variant_only=True) if isinstance(x, dict) else x for x in extra[k]]
        conv = d.setdefault("conversation", {}) if isinstance(d.get("conversation", {}), dict) else {}
        rub = d.setdefault("rubric", {}) if isinstance(d.get("rubric", {}), dict) else {}
        conv["reveal_if_asked"] = list(conv.get("reveal_if_asked") or []) + list(extra["reveal_if_asked"])
        for k in ("criteria", "harms", "key_facts"):
            rub[k] = list(rub.get(k) or []) + list(extra[k])
        d["variant"] = {"id": v.get("id"), "label": v.get("label")}
        out.append((v.get("id"), d))
    return out
