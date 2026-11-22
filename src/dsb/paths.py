"""Where things live.

Code and configuration are in the git repository (ROOT). Data is not: it is pulled from object storage
into DATA by `dsb data pull` (see docs/DATA.md), one sub-directory per segment.

  DSB_ROOT      overrides the repository root (default: two levels above this package)
  DSB_DATA_DIR  overrides the data directory (default: <ROOT>/data)
"""
import os
import pathlib

ROOT = pathlib.Path(os.environ.get("DSB_ROOT") or pathlib.Path(__file__).resolve().parents[2])
SPEC = ROOT / "spec"
BUILD = ROOT / "build"                       # generated prompt files; not committed
RUN_LOGS = ROOT / ".context" / "runs"        # raw agent transcripts from pipeline runs; local scratch

DATA = pathlib.Path(os.environ.get("DSB_DATA_DIR") or ROOT / "data")

# segment: cases (what an evaluation needs)
CASES_SEGMENT = DATA / "cases"
CASES = CASES_SEGMENT / "benchmarks"         # <timescale>/<AREA>/<id>-<slug>.md

# segment: authoring (what changing the benchmark needs, in addition to cases)
AUTHORING = DATA / "authoring"
AREAS = AUTHORING / "areas"                  # <AREA>/plan.md, subareas.yaml, slots/, cards/
REVIEWS = AUTHORING / "reviews"              # factcheck/<id>.json, audit/<id>.json
PIPELINE = AUTHORING / "pipeline"            # ledger.jsonl, selected.txt, reports, STATE.md

# segment: evidence (what judging the benchmark's quality needs)
EVIDENCE = DATA / "evidence"
TRIALS = EVIDENCE / "trials"

# segment: history (superseded material kept for the record)
HISTORY = DATA / "history"


def rel(path):
    """Path as an agent working in ROOT should be told it: relative to ROOT where possible."""
    try:
        return str(pathlib.Path(path).resolve().relative_to(ROOT.resolve()))
    except ValueError:
        return str(path)
