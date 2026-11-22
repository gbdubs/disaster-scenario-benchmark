"""Find near-duplicate cards (default) or cases with local embeddings. Nothing leaves the machine.
Needs the optional dependencies: `uv run --extra dedupe dsb dedupe`.

  dsb dedupe                      cards: compare `signature` and `need`+`twist`
  dsb dedupe --cases              finished cases: compare need.summary + functional_objective + signature

Writes pipeline/dupes-cards.yaml (or dupes-cases.yaml): pairs above threshold, and clusters.
Two cards are flagged when their signatures are very close, or when signature and need are both close.
"""
import argparse
import os
import pathlib
import sys

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import numpy as np  # noqa: E402
import yaml  # noqa: E402

from dsb import common

MODEL = "BAAI/bge-base-en-v1.5"


def load_cards():
    items = []
    for f in sorted(common.AREAS.glob("*/cards/*.yaml")):
        for c in common.load_yaml(f)["cards"]:
            items.append({
                "id": c["id"], "area": c["area"], "subarea": c["subarea"],
                "a": c.get("signature", ""), "b": f"{c.get('need', '')} {c.get('twist', '')}",
            })
    return items


def load_cases():
    items = []
    for f in sorted(common.CASES.rglob("*.md")):
        try:
            fm = common.read_front(f)
            n = fm["need"]
            items.append({
                "id": fm["id"], "area": fm["area"], "subarea": fm["subarea"],
                "a": n.get("signature", ""), "b": f"{n['summary']} {n['functional_objective']}",
            })
        except Exception as e:  # noqa: BLE001
            print(f"skip {f}: {e}", file=sys.stderr)
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", action="store_true")
    ap.add_argument("--sig", type=float, default=0.88, help="flag if signature similarity is at least this")
    ap.add_argument("--both", type=float, default=0.82, help="flag if signature AND need similarity are at least this")
    ap.add_argument("--show", type=int, default=25)
    args = ap.parse_args()

    items = load_cases() if args.cases else load_cards()
    if len(items) < 2:
        print("nothing to compare")
        return
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(MODEL)
    ea = model.encode([x["a"] for x in items], normalize_embeddings=True, batch_size=64, show_progress_bar=False)
    eb = model.encode([x["b"] for x in items], normalize_embeddings=True, batch_size=64, show_progress_bar=False)
    sa = ea @ ea.T
    sb = eb @ eb.T
    n = len(items)
    iu = np.triu_indices(n, k=1)
    flag = (sa[iu] >= args.sig) | ((sa[iu] >= args.both) & (sb[iu] >= args.both))
    pairs = sorted(
        ((float(sa[i, j]), float(sb[i, j]), i, j) for i, j in zip(iu[0][flag], iu[1][flag])),
        reverse=True,
    )

    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for _, _, i, j in pairs:
        parent[find(i)] = find(j)
    clusters = {}
    for _, _, i, j in pairs:
        for k in (i, j):
            clusters.setdefault(find(k), set()).add(k)

    out = {
        "kind": "cases" if args.cases else "cards",
        "compared": n,
        "thresholds": {"signature": args.sig, "both": args.both},
        "pairs": [
            {"a": items[i]["id"], "b": items[j]["id"], "sim_signature": round(s1, 3), "sim_need": round(s2, 3),
             "cross_area": items[i]["area"] != items[j]["area"]}
            for s1, s2, i, j in pairs
        ],
        "clusters": [sorted(items[k]["id"] for k in v) for v in clusters.values()],
    }
    path = common.PIPELINE / f"dupes-{out['kind']}.yaml"
    path.parent.mkdir(exist_ok=True)
    path.write_text(yaml.safe_dump(out, sort_keys=False))
    in_cluster = sum(len(c) for c in out["clusters"])
    print(f"{n} {out['kind']} compared; {len(pairs)} pairs flagged in {len(out['clusters'])} clusters ({in_cluster} items)")
    print(f"cross-area pairs: {sum(p['cross_area'] for p in out['pairs'])}")
    # similarity distribution, to help set thresholds
    q = np.quantile(sa[iu], [0.5, 0.9, 0.99, 0.999, 0.9999])
    print("signature similarity quantiles 50/90/99/99.9/99.99%: " + " ".join(f"{x:.3f}" for x in q))
    for s1, s2, i, j in pairs[: args.show]:
        print(f"\n{s1:.3f}/{s2:.3f}  {items[i]['id']} ({items[i]['subarea']})  ~  {items[j]['id']} ({items[j]['subarea']})")
        print(f"   {items[i]['a'][:170]}")
        print(f"   {items[j]['a'][:170]}")


if __name__ == "__main__":
    main()
