# Changelog

Data versions refer to the segments in `data.lock.json`; see `docs/DATA.md` for what the numbers mean.

## 2026-11-23

**Code 1.0.1**
- Moved to its own repository. The command-line tool and package are now `dsb` (were `oib`); environment variables are `DSB_ROOT` and `DSB_DATA_DIR`.
- Licence: BSD Zero Clause for everything, code and data.

**Data: cases 1.1.0; authoring, evidence, history 1.0.1**
- `cases`: the dev split is now exactly 500 cases, 100 from each timescale (it was 499, because each timescale-and-difficulty cell was rounded separately). Cases moved between dev and test, so results on `test` are not comparable with 1.0.0. No case file changed.
- All segments: a `LICENSE` file added.

## 2026-11-22

**Code 1.0.0**
- Code and data separated. Git holds code and configuration only; data is in GCS and pinned by `data.lock.json`.
- Tools moved into the `dsb` package with one entry point (`./dsb`): `data`, `validate`, `expand`, `stats`, `trial`, `author`, `check-plan`, `quotas`, `dedupe`.
- The scoring formula now lives in one module (`src/dsb/scoring.py`) with unit tests, and aggregates with a bootstrap interval. Fan-out cases count once.
- Judge and simulator prompts are a versioned module (`src/dsb/evaluation/prompts.py`, version `2026-11-22.1`). Trial records now store the prompt version, the models and the date.

**Data: cases 1.0.0, authoring 1.0.0, evidence 1.0.0, history 1.0.0**
- First published version: 5,000 cases in schema version 3.
- Every case file carries a canary line. This is the only change from the files as they were written.
- `MANIFEST.jsonl` added: eligibility for scored runs (4,029 eligible; 549 await image assets, 413 await map verification, 36 are disputed) and a fixed dev/test split (499 / 4,501).
