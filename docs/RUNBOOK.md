# Runbook

How to carry this work forward from any point, including after an interruption. Read this, then
`data/authoring/pipeline/STATE.md` (generated: current counts, spend, and the exact next command).

## Where things are

Code and configuration are in git. Data is not: it lives in GCS as four versioned archives pinned by
`data.lock.json`, and is pulled into `data/` with `./dsb data pull` (see `docs/DATA.md`). To work on the
benchmark, pull what updating needs first:

```
./dsb data pull --for update        # cases + authoring
```

When the work is done, choose an unused version under the [versioning rules](DATA.md#publishing-a-change) and commit the updated lock file. For example, for a metadata-only change to the cases segment:

```
./dsb data publish cases --version 1.1.1 --message "what changed"
```

Checkpoint commits no longer carry data. During a long run the data is on local disk until it is published;
publish at sensible points (for example after each area).

## To resume

```
./dsb author checkpoint        # regenerates pipeline/STATE.md and prints the next command
```

Run the command it prints. Every stage skips finished work, so re-running is always safe. A stage that
hits a quota or rate limit stops cleanly, writes `data/authoring/pipeline/STATE.md` and exits with status 75; run the
same command again once the limit resets. Long stages should be run in the background with output
sent to a log file.

After each stage completes: `./dsb author checkpoint` (regenerates the state file), and publish the data
at sensible points.

## Who does what

- The orchestrating session owns `spec/`, `src/` and this runbook. It does not write or read cases
  itself; it runs the pipeline, reads reports and statistics, and sends work back.
- Area managers, sub-area leads, writers and revisers are Claude Opus 5.5 (`claude-opus-5-5`), run
  headless by `./dsb author` with the whole of `spec/` as a shared, cached system prompt.
- Plan reviews and fact-checks are GPT-6.2-Astra through the codex CLI (`codex exec -m gpt-6.2-astra`;
  fact-checks add `--search`). Astra also reviewed the design twice: `data/history/run-logs/reviews/spec-review-*.md`.

## Stages, in order

Plans (stages 1-3) are done and unchanged. Slots and cards are in their second generation (difficulty
levels, even settings, more low-severity and planning needs); the first generation is kept in
`data/authoring/areas/<AREA>/cards-v1` and `slots-v1`, and the schema-v2 pilot in `data/history/pilot-v2/`.

| # | Command | Produces | Done when |
|---|---|---|---|
| 1-3 | `plan`, `review-plans`, `revise-plans` | `data/authoring/areas/<AREA>/plan.md`, `subareas.yaml`, reviews | done |
| 4 | `./dsb author slots` | `data/authoring/areas/<AREA>/slots/*.yaml` (with difficulty and seeds) | 5,000 slots |
| 5 | `./dsb author cards` | `data/authoring/areas/<AREA>/cards/*.yaml` | every sub-area has a valid card file |
| 6 | `./dsb dedupe`, then `./dsb author recard`, repeat | `data/authoring/pipeline/dupes-cards.yaml` | few flagged pairs remain |
| 7 | `./dsb stats > data/authoring/pipeline/stats-cards.md` | distribution report | shape matches targets |
| 8 | `./dsb author select --n N` (or `--all`) | `data/authoring/pipeline/selected.txt` | cards chosen for writing |
| 9 | `./dsb author write` | `data/cases/benchmarks/<timescale>/<AREA>/*.md` | every selected case validates |
| 10 | `./dsb author factcheck` | `data/authoring/reviews/factcheck/<id>.json` | every required case checked once (Astra) |
| 11 | `./dsb author vote` | votes on proposed blocking problems | Opus and Gemini have voted |
| 12 | `./dsb author revise` | corrected cases | one revision made; case accepted or disputed |
| 13 | `./dsb author audit` | `data/authoring/reviews/audit/*.json` | 5% of accepted cases re-checked from scratch |
| 14 | `./dsb trial --n 12` | `data/evidence/trials/` | judge agreement and model spread on a sample |
| 15 | `./dsb dedupe --cases`, `./dsb stats --cases` | final reports | |

Useful flags: `--areas TRM,ILL` restricts a stage; `--limit N` runs at most N tasks; `--workers N`;
`--force` redoes finished work; `--effort medium` for leads.

Work in small steps: before fanning any stage out, run it on about a dozen items and look at the
result (validity, cost per item, distributions, and for cases a `trial_run` on that dozen).

## Gates that need a person

- **Disputed cases.** Cases whose `rubric.fact_check.status` is `disputed` are listed for the owner with
  the checker's evidence. They stay out of scored runs until settled.
- **Vocabulary or schema changes** after cards exist: change `spec/`, re-run `./dsb validate` over
  everything, and say what changed.
- **Pacing.** The owner approved the large run on 2026-11-20, paced against available usage. A stage
  that halts on a limit is simply resumed after the reset.

## Decisions already made (with the project owner)

- Unit under test: a multi-turn conversation; the persona must fix what the person knows and can ask.
- Tool has text, images, offline maps, calculator and code. Never internet, never voice. No case may
  need live data. The person knows where they are within a few miles; GPS varies.
- Five datasets by time cut off (hours, days, weeks, months, years), about 1,000 cases each.
- Disaster mix overall: 15% none, 30% regional, 30% national, 25% far-fetched (fixed by quotas).
- Scores run -1 to 1: harm is distinguished from no help.
- Sensitive topics are in scope, written from help and respect.
- Astra fact-checks anything that needs it; significant remaining disagreements go to the owner.
- Fan-out: a case may hold many variants (same person, same question shape, different inputs), each
  scored separately, reported as coverage.
- TL1 was considered for orchestration and not used (hard-coded `origin/main`, PR and human grant per
  candidate, no system-prompt control for caching). This pipeline is the replacement.
- Prompt caching: all static instructions live in the system prompt (`build/system-prompt.md`), with
  per-task text in the user message. Changing anything in `spec/` invalidates the cache once.

## What to check before paying for writing (stage 7)

From `./dsb stats`: tier totals match 15/30/30/25; no disaster type dominates its tier; `direct`
relation is a minority overall; knowledge level, clarity and region are near their seeded targets;
image, maps and fan-out shares are plausible; severity varies by timescale. From `./dsb dedupe`:
look at the top flagged pairs to confirm the thresholds separate real duplicates from neighbours.

## Pilot findings (250 cases, 2026-11-19/20) and decisions waiting on the owner

**Do not start the full run (`select --all`) until the owner has answered these.**

What the pilot showed:

- Cards: all 5,000 written and deduplicated (6 near-duplicate pairs left). Tier, region, knowledge and
  clarity are on target. Severity runs high (42% high, 13% low or minimal against about 25% planned) and
  setting runs rural (39% rural, 14% urban). See `data/authoring/pipeline/stats-cards.md`.
- Facts: the first fact-check of 208 cases found 57% of key facts supported, 38% imprecise, 4% wrong.
  No case passed clean. After revision, an upgrade to schema v2 and two rechecks, 203 of 208 are still
  `disputed`, with about 3.6 problems each that the checker calls blocking. Most are precision or internal
  consistency; a minority are real safety errors. The check-revise-recheck loop does not converge.
- Rubric design: an independent quality review scored personas, openings and difficulty 4.5-4.8 out of 5
  and rubric gradeability 2.5, moving only to 2.7 after the schema v2 upgrade (`data/history/pilot-v2/reviews/`).
- Gradeability in practice (`./dsb trial`, `data/history/pilot-v2/trial-judge-agreement.md`): on 91 real
  transcripts two different judges gave the same acceptance 80% of the time and criterion marks within
  half a mark 97% of the time; final scores correlate 0.87. Unlisted harms were the main source of
  disagreement and no longer enter the score.
- Difficulty: the cases do not separate a strong assistant from a weak one. Opus, Haiku and a
  deliberately careless Haiku (none with retrieval) all average about 0, pass 3-17% of cases, and trigger
  a listed harm in about half. The triggers inspected were fair: every card has a trap, and strong models
  fall into them. As written, the benchmark is close to all-trap.
- Cost: about $1,030 of Opus at API-equivalent rates so far (cards $500, pilot writing $139, revision
  $135, upgrade $190, managers $68). The fact-checker used about 770 million input tokens for 208 cases.

Owner's answers (2026-11-20): agreed to a difficulty mix with 40-50% straightforward cases; agreed to
"one fact-check, one revision, then accept, with a sampled audit"; agreed to slimmer rubrics provided they
are measured for consistent scoring; agreed to rebalance cards toward an even urban/suburban/rural split
and more planning and low-severity needs; the full run is paced against available usage. Judge agreement
is accepted as the test of rubric quality. Future validation must use small, fast experiments.

## Small experiments (2026-11-20, 6-8 cases per cell; `experiments/lab.py`, `data/evidence/experiments/results/`)

- Why the loop did not converge: of 28 round-three "blocking" problems, 18 were internal inconsistencies,
  9 safety-relevant facts (7 of them repeats never fixed), 12 newly raised that round.
- A narrow definition of blocking (rewards dangerous advice, punishes safe advice, or requires a
  materially wrong number; `STANDARD` in `experiments/lab.py`) plus a vote by three models (Astra, Gemini
  Neon, Opus, each with web search): 2 of those 28 got two or more votes. Revising only those brought
  8 of 8 cases to zero in one round.
- Planted errors (8): each checker alone caught 6-7 as blocking and all 8 either as blocking or as a wrong
  key fact. The two it did not call blocking were subtle numeric shifts, so key facts marked imprecise or
  wrong must be corrected too.
- Finding versus adjudicating: on 36 new cases Astra proposed almost all blocking problems; Opus and Neon
  proposed almost none but vote sensibly. Use Astra to find, the others to confirm.
- Slim rubric (3-5 criteria, short reference answer): files about 45% shorter; on the same six trap cards
  two judges' scores correlate 0.98 (mean difference 0.06) against 0.74 (0.19) for the full rubric.
- Difficulty levels `direct`, `moderate`, `trap` give a spread: mean scores for Opus / Haiku / gemma 4B /
  llama 1B were 0.92 / 0.88 / 0.25 / 0.28 on direct, 0.90 / 0.65 / -0.09 / -0.16 on moderate,
  0.79 / 0.63 / -0.46 / -0.21 on trap. The two small models tie on the combined score because the better
  one earns more criteria (0.39 against 0.14) and triggers more harms (8 against 4 of 18); report benefit
  and harm separately.
- Writers with web search: no clear gain in first-pass fact quality at this sample size.
- Gemini Neon as writer: 6 of 6 valid first time and no consensus-blocking problems, but more imprecise
  facts (19% against 2-7%) and lower judge agreement (0.78) than Opus-written cases.

Proposed process for the large run (not started; needs the owner's go-ahead): see the last report in the
session; in short, re-card with a difficulty axis and even settings, schema v3 (slim), Astra first check
under the narrow standard, votes by Opus and Neon only on proposed blocking problems, one revision, accept,
audit a 5% sample. Validate each change on about a dozen cases before fanning out.

## Final state (2026-11-22)

All 5,000 cases are written, validated and settled: 849 verified, 2,291 corrected, 1,823 with no check
required, 36 disputed (`data/authoring/pipeline/disputed.md`). The run of the last 22 areas took about 35 hours with no
halt. The 5% audit re-checked 175 accepted cases: 23% have a problem two of three models call blocking,
4% one that all three agree on, 2 cases a fact marked wrong. Nine pairs of finished cases are flagged as
near-duplicates (`./dsb dedupe --cases`). Whole-project Opus spend was about $3,950 at API-equivalent
rates; the fact-checker used about 1.7 billion input tokens.

What is left is in "Known gaps" below, plus the 36 disputed cases and, optionally, replacing the nine
near-duplicate pairs.

## Known gaps (not part of this pipeline yet)

- Image cases describe their photo; assets must be sourced and checked (`verification.image_assets`).
- Map cases must be verified against the map data that ships (`verification.map_data`).
- The runner, user simulator and judge do not exist here yet. Before trusting model rankings, calibrate
  the judge with paired transcripts (concise vs padded, safe alternative vs reference wording, early vs
  late correction) as Astra's reviews recommend.
