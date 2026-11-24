"""Case access for the workbench: the manifest as an index, case files, fan-out variants, and the views
each role is allowed to see (spec/SCHEMA.md, "The simulator contract")."""
import copy
import functools
import json
import pathlib
import re

from dsb import common
from dsb.paths import CASES_SEGMENT

MANIFEST = CASES_SEGMENT / "MANIFEST.jsonl"


@functools.lru_cache(maxsize=1)
def manifest():
    if not MANIFEST.exists():
        return []
    return [json.loads(line) for line in MANIFEST.read_text().splitlines() if line.strip()]


def manifest_by_id():
    return {r["id"]: r for r in manifest()}


def runnable(row):
    """Can the workbench play this case today? Image and map cases need assets the harness cannot supply yet."""
    caps = row.get("capabilities") or []
    return "image" not in caps and "maps" not in caps


@functools.lru_cache(maxsize=4096)
def _load(case_id):
    row = manifest_by_id().get(case_id)
    if row is None:
        raise KeyError(f"unknown case {case_id}")
    path = CASES_SEGMENT / row["path"]
    text = path.read_text()
    fm = common.read_front(path)
    body = text.split("\n---\n", 1)[1] if "\n---\n" in text else ""
    return fm, body


def load(case_id, variant=None):
    """(frontmatter, body) for a case, expanded to one variant if it is a fan-out case."""
    fm, body = _load(case_id)
    fm = copy.deepcopy(fm)
    if variant:
        for vid, d in common.expand_variants(fm):
            if vid == variant:
                v = next(x for x in fm["fanout"]["variants"] if x.get("id") == vid)
                return d, common.substitute(body, v.get("values") or {})
        raise KeyError(f"{case_id} has no variant {variant}")
    return fm, body


def variants(case_id):
    fm, _ = _load(case_id)
    return [vid for vid, _ in common.expand_variants(fm)]


def sections(body):
    """The Markdown body split into its four sections."""
    out = {}
    for m in re.finditer(r"^## (.+?)\n(.*?)(?=^## |\Z)", body, re.S | re.M):
        out[m.group(1).strip()] = m.group(2).strip()
    return out


def reveal_ids(fm):
    return [f"R{i + 1}" for i, _ in enumerate(fm["conversation"].get("reveal_if_asked") or [])]


def person_view(fm):
    """What the person (and so the simulator) may know, with reveal facts labelled R1, R2, ..."""
    conv = copy.deepcopy(fm["conversation"])
    conv["attachments"] = [{k: a.get(k) for k in ("id", "kind", "sent_with", "description")} for a in conv.get("attachments") or []]
    conv["reveal_if_asked"] = [{"id": f"R{i + 1}", **r} for i, r in enumerate(conv.get("reveal_if_asked") or [])]
    return {k: fm[k] for k in ("timescale", "time_since_onset", "disaster", "user")} | {"conversation": conv}


def comprehension_profile(user):
    """The reading and retention budget the comprehension model works within.

    Deterministic from the case, so it is the same in every run and shown in the UI. Technical literacy sets
    how much of a reply the person reads carefully and how many points they keep; domain knowledge moves the
    retention cap by one either way.
    """
    lit = user.get("technical_literacy") or "medium"
    careful = {"low": 120, "medium": 250, "high": 450}.get(lit, 250)
    cap = {"low": 3, "medium": 5, "high": 7}.get(lit, 5)
    kl = user.get("knowledge_level")
    cap += {"novice": -1, "practitioner": 1, "expert": 1}.get(kl, 0)
    return {"careful_words": careful, "retain_cap": max(2, cap), "technical_literacy": lit, "knowledge_level": kl}


def case_path(case_id):
    return pathlib.Path(CASES_SEGMENT / manifest_by_id()[case_id]["path"])
