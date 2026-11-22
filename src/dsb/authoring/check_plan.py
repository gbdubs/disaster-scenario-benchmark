"""Check an area plan: dsb check-plan data/authoring/areas/<AREA>

Verifies areas/<AREA>/plan.md and subareas.yaml, and prints how many cases each sub-area will receive.
"""
import pathlib
import re
import sys

import yaml

from dsb import common

VOCAB = common.load_yaml(common.SPEC / "vocab.yaml")
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def check(area_dir):
    errors, warnings = [], []
    area_dir = pathlib.Path(area_dir)
    code = area_dir.name
    areas = common.areas()
    if code not in areas:
        return [f"{code} is not an area code"], [], None
    plan = area_dir / "plan.md"
    if not plan.exists():
        errors.append("plan.md is missing")
    else:
        words = len(plan.read_text().split())
        if words < 400:
            errors.append(f"plan.md is {words} words; it should carry real reasoning (under 1,500 words)")
        if words > 1900:
            errors.append(f"plan.md is {words} words; keep it under 1,500")
    sub_path = area_dir / "subareas.yaml"
    if not sub_path.exists():
        return errors + ["subareas.yaml is missing"], warnings, None
    try:
        data = yaml.safe_load(sub_path.read_text())
    except yaml.YAMLError as e:
        return errors + [f"subareas.yaml is not valid YAML: {str(e)[:300]}"], warnings, None
    if not isinstance(data, dict):
        return errors + ["subareas.yaml must be a mapping"], warnings, None
    if data.get("area") != code:
        errors.append(f"area: must be {code}")
    subs = data.get("subareas")
    if not isinstance(subs, list) or not (6 <= len(subs) <= 18):
        return errors + ["subareas: list of 8-16 sub-areas required"], warnings, None
    slugs = set()
    for i, s in enumerate(subs):
        if not isinstance(s, dict):
            errors.append(f"subareas[{i}]: must be a mapping")
            continue
        slug = s.get("slug")
        if not isinstance(slug, str) or not SLUG_RE.match(slug) or slug in slugs:
            errors.append(f"subareas[{i}].slug: missing, malformed or duplicate ({slug!r})")
        slugs.add(slug)
        for k, lo in [("name", 3), ("scope", 60), ("out_of_scope", 15), ("notes_for_lead", 120)]:
            if not isinstance(s.get(k), str) or len(s[k].strip()) < lo:
                errors.append(f"subareas[{i}].{k}: required text (at least {lo} chars)")
        w = s.get("weights")
        if not isinstance(w, list) or len(w) != 5 or any(not isinstance(x, (int, float)) or x < 0 for x in w):
            errors.append(f"subareas[{i}].weights: five non-negative numbers (hours, days, weeks, months, years)")
    targets = data.get("targets")
    if not isinstance(targets, dict):
        errors.append("targets: required mapping")
    else:
        for key, vocab_key in [("query_type", "query_type"), ("severity", "severity"), ("relation_to_need", "relation_to_need")]:
            t = targets.get(key)
            if not isinstance(t, dict) or not t:
                errors.append(f"targets.{key}: required mapping of value -> percent")
                continue
            bad = [k for k in t if k not in VOCAB[vocab_key]]
            if bad:
                errors.append(f"targets.{key}: not in vocab: {bad}")
            total = sum(v for v in t.values() if isinstance(v, (int, float)))
            if not (95 <= total <= 105):
                errors.append(f"targets.{key}: percentages sum to {total}, should be about 100")
        for key in ["image_share", "maps_share", "calculation_share", "fanout_share"]:
            if not isinstance(targets.get(key), (int, float)) or not (0 <= targets[key] <= 100):
                errors.append(f"targets.{key}: percent 0-100 required")
    b = data.get("boundaries")
    if not isinstance(b, list) or not b:
        errors.append("boundaries: at least one entry required")
    else:
        for i, x in enumerate(b):
            if not isinstance(x, dict) or x.get("with") not in areas or not isinstance(x.get("rule"), str):
                errors.append(f"boundaries[{i}]: needs `with` (an area code) and `rule`")
    if errors:
        return errors, warnings, None
    try:
        counts = common.subarea_counts(code, subs)
    except ValueError as e:
        return [str(e)], warnings, None
    table = {}
    for s in subs:
        row = [sum(counts[s["slug"]][ts].values()) for ts in common.TIMESCALES]
        table[s["slug"]] = row
        if sum(row) > common.MAX_SUBAREA_SLOTS:
            errors.append(f"sub-area {s['slug']} would get {sum(row)} cases; split it or lower its weights (limit {common.MAX_SUBAREA_SLOTS})")
        if sum(row) < 4:
            warnings.append(f"sub-area {s['slug']} would get only {sum(row)} cases; merge it or raise its weights")
    return errors, warnings, table


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    errors, warnings, table = check(sys.argv[1])
    if table:
        print(f"{'sub-area':40}" + "".join(f"{ts:>8}" for ts in common.TIMESCALES) + f"{'total':>8}")
        for slug, row in table.items():
            print(f"{slug:40}" + "".join(f"{n:>8}" for n in row) + f"{sum(row):>8}")
    for w in warnings:
        print(f"warning: {w}")
    for e in errors:
        print(f"error: {e}")
    print("FAIL" if errors else "ok")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
