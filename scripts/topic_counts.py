"""Refresh the public table from the pinned cases manifest, without exporting any case text."""
import json
from collections import Counter

import yaml

from dsb import data
from dsb.paths import ROOT, SPEC
from dsb.workbench.cases import manifest


def snapshot():
    lock = data.load_lock()
    if data.local_state(lock, "cases")[0] != "current":
        raise ValueError("Run ./dsb data pull cases to get the pinned archive")
    areas = yaml.safe_load((SPEC / "areas.yaml").read_text())["areas"]
    scales = yaml.safe_load((SPEC / "vocab.yaml").read_text())["timescale"]
    rows = manifest()
    counts = Counter((row["area"], row["timescale"]) for row in rows)
    eligible = [row for row in rows if row["eligible"]]
    summary = {
        "total": len(rows), "areas": len(areas), "eligible": len(eligible),
        **Counter(row["split"] for row in eligible),
        "test_conversations": sum(row["variants"] or 1 for row in eligible if row["split"] == "test"),
    }
    table = {a: {t: counts[a, t] for t in scales} for a in areas}
    if sum(sum(row.values()) for row in table.values()) != counts.total():
        raise ValueError("Unknown area or timescale in manifest")
    return {"version": lock["segments"]["cases"]["version"], "summary": summary, "counts": table}


if __name__ == "__main__":
    out = ROOT / "website" / "topic_counts.json"
    out.write_text(json.dumps(snapshot(), indent=2) + "\n")
    print(f"Wrote {out}")
