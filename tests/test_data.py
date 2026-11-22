import json

from dsb import data
from dsb.paths import ROOT


def tree(tmp_path, name, files):
    d = tmp_path / name
    for rel, text in files.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(text)
    return d


def test_same_contents_give_the_same_archive_bytes(tmp_path):
    files = {"b/two.md": "two", "a.md": "one", "c/d/three.md": "three"}
    z1 = data.pack(tree(tmp_path, "x", files), tmp_path / "1.zip")
    z2 = data.pack(tree(tmp_path, "y", dict(reversed(list(files.items())))), tmp_path / "2.zip")
    assert data.sha256_file(z1) == data.sha256_file(z2)


def test_tree_hash_sees_edits_but_not_the_pull_marker(tmp_path):
    d = tree(tmp_path, "x", {"a.md": "one", "b.md": "two"})
    before, n = data.tree_hash(d)
    (d / data.MARKER).write_text("{}")
    assert data.tree_hash(d) == (before, n)
    (d / "a.md").write_text("changed")
    assert data.tree_hash(d)[0] != before


def test_lock_file_is_consistent():
    lock = json.loads((ROOT / "data.lock.json").read_text())
    assert set(lock["segments"]) == {"cases", "authoring", "evidence", "history"}
    for use in lock["uses"].values():
        assert set(use["segments"]) <= set(lock["segments"])
    for name, seg in lock["segments"].items():
        assert seg["audience"] and seg["contains"]
        if seg.get("object"):   # a published segment is pinned exactly
            assert seg["object"].startswith(f"{name}/") and len(seg["sha256"]) == 64 and seg["generation"]


def test_uses_resolve_to_segments():
    lock = json.loads((ROOT / "data.lock.json").read_text())
    assert data.resolve_segments(lock, [], "update") == ["cases", "authoring"]
    assert data.resolve_segments(lock, ["all"]) == ["cases", "authoring", "evidence", "history"]


def test_dev_split_is_exactly_a_tenth_of_every_timescale_and_stable():
    rows = [{"id": f"{ts[0].upper()}-AAA-{i:04d}", "timescale": ts, "difficulty": d}
            for ts in ("hours", "days") for d, n in (("direct", 454), ("moderate", 300), ("trap", 246)) for i in range(n)]
    for k, r in enumerate(rows):
        r["id"] += f"-{k}"
    data.assign_splits(rows)
    for ts in ("hours", "days"):
        assert sum(r["split"] == "dev" for r in rows if r["timescale"] == ts) == 100
    first = {r["id"]: r["split"] for r in rows}
    data.assign_splits(list(reversed(rows)))
    assert first == {r["id"]: r["split"] for r in rows}
