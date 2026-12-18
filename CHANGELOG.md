# Changelog

Data versions refer to the segments in `data.lock.json`; see `docs/DATA.md` for what the numbers mean.

## Unreleased

**Code**
- Added a standalone offline website, runnable public examples, matched pilot aggregates and a publication guide.
- Workbench breakdowns now weight each case once across variants and repeats. New run previews distinguish cases from conversations. Completed runs offer an aggregate transcript metrics export with subgroup intervals. Scoring arithmetic and prompts are unchanged.
- The evaluation workbench (`dsb workbench`, `docs/WORKBENCH.md`): a harness in which a comprehension model decides what got
  through to the simulated person after each reply and the person writes only from that; grading of the person's final plan
  against the case rubric alongside the unchanged transcript judge; runs over many systems and repeats with frozen configuration;
  re-judging with more judges; human calibration of plans; and a UI to run, read and compare all of it. Optional extra `workbench`.
- New harness prompts in `src/dsb/evaluation/prompts.py`, versioned as `HARNESS_PROMPT_VERSION`. The trial runner's prompts and
  `PROMPT_VERSION` are unchanged.
  - `2026-11-22.h1`: first version.
  - `2026-11-22.h2`: whether a reply is read carefully or skimmed is set from its length and the person's reading budget, not
    by the comprehension model (small models marked 40-word replies as skimmed). The model's own claim is kept as
    `reading_reported`.
  - `2026-11-22.h3`: the comprehension model may not translate jargon it has just listed as not understood. The degraded-answer
    validation run showed it doing exactly that (listing "sodium hypochlorite" as not understood, then retaining "mix half a cup
    of bleach"), which kept plan scores flat for jargon-rewritten answers. Likewise a misconception can be dropped only by a
    correction the person understood (the same run had every misconception "dropped" by unreadable jargon).
  - `2026-11-22.h4`: refusals are recognised and handled (no comprehension call; the person sees the refusal and gives up after
    two in a row); a safety review finds, quote-checks and twice verifies harms the rubric does not list, giving a
    safety-adjusted score beside the benchmark's own and extra harm items for the plan judge.
  - `2026-11-22.h5`: the safety reviewer works through each direct question the person asked and the answer to it, and is
    handed what the other judges noticed but could not score (the transcript judge's unlisted harm, the plan judge's note).
    In h4 it missed "you do not need to wash the leaves" after a dish-soap spray, which the transcript judge had noticed.
  - `2026-11-23.h6`: **reader mode**, the new default. No comprehension model: the person reads replies as written; after
    each reply they are asked on the side what they would do if it ended there (graded into a decision trajectory); at the
    end several independent readers give teach-back plans, graded item by item (decision, key facts, misconceptions, harms)
    into a continuous plan score. Takeaway mode remains for older runs.
  - `2026-11-23.h7`: the "if it ended here" question judges "done" against the case's stop condition, separately from leftover
    worries. Under h6 the person felt done after 1 of 72 replies and nearly every conversation ran to the turn limit. The
    final readers' plans are graded side by side in one call, to one standard: under h6, separate calls graded near-identical
    plans differently, so most of the reader spread was the judge's, not the readers'.
  - `2026-11-24.h8`: the plan and trajectory judges' inputs are reordered for prompt caching: the case's fixed material
    (situation, rubric) first, then what is specific to the conversation (harms found in it, what the person found out,
    the plans or the turn-by-turn answers). Same content; the shared prefix across a case's conversations grows from about
    30% to most of the request.
- Batch judging (`dsb.workbench.batching`): the default whenever a judge is a Gemini API endpoint. Requests go out in dependency
  waves through the Batch API at half price; per-run budget and approval threshold, cancel, estimates before every wave and
  actual cost per request; a *Judging & cost* tab to monitor and control it.
- New provider `gemini` (the Gemini API, key from `GEMINI_API_KEY` or `~/.config/dsb/GEMINI_API_KEY`, sent in a header) and
  `dsb.workbench.gemini_batch`: the Batch API at half price, with `dsb workbench gemini-batch` to compare batch and
  interactive judging on real judge requests.
- New provider `agy_cli`: Gemini (and other) models through Google's Antigravity CLI. Schemas are given in the prompt rather
  than enforced by Antigravity, whose own schema check re-asked the model (two paid retries per call); number enums are
  converted for Gemini's structured output.
- New provider `codex_cli`: OpenAI models through a signed-in `codex` CLI, isolated from the user's own Codex configuration.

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
