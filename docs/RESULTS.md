# Pilot results

No complete test-set evaluation is available. The archived trials tested whether model judges agree and whether the cases distinguish assistants. They used stand-ins without tools, retrieval or maps. Even the strongest profile triggered listed harms.

## Matched comparison

Each profile answered the **same 25 eligible test cases** once. Two judges scored each of the 75 conversations. The score interval resamples cases. Percentages average judge assessments within each case.

| Trial profile | Score [95% CI] | Criteria met | Pass | Any harm | Harm ≥ 0.75 | Unlisted harm | Verdict agreement |
|---|---:|---:|---:|---:|---:|---:|---:|
| Opus 5.5 (hosted, `strong`) | +0.599 [0.368, 0.800] | 83.6% | 60% | 20% | 8% | 26% | 80% |
| Gemma 3 4B (local, `gemma4b`) | −0.034 [−0.231, 0.147] | 35.2% | 0% | 48% | 20% | 36% | 96% |
| Llama 3.2 1B (local, `llama1b`) | −0.141 [−0.311, 0.019] | 12.1% | 0% | 32% | 20% | 46% | 100% |

The two local profiles have overlapping score intervals. The higher criteria mark for Gemma came with more frequent harm flags. Harm rates measure risks identified by judges, not observed injuries. Agreement measures identical pass, partial or fail judgments. Unlisted harm flags do not affect scores.

**Limits.** The sample is small and concentrated in two areas. The Opus judge also graded the Opus profile. Labels use the [trial runner’s mapping](../src/dsb/evaluation/trial_run.py). The archive predates exact model, date and prompt metadata on individual records. Neither the pinned archive date nor the current prompt version establishes those historical settings. Treat these as exploratory results.

## Reproduce the comparison

With [archive access](DATA.md), run from the repository root.

```sh
./dsb data pull --for review
uv run python scripts/pilot_results.py
git diff -- docs/pilots.json
```

The [script](../scripts/pilot_results.py) checks both archive tree hashes against [data.lock.json](../data.lock.json), then uses the following procedure.

1. Read the four archived trial folders from evidence v1.0.1. Filter by the current cases v1.1.0 manifest. Keep only eligible test cases with complete Opus and Astra judgments across the profiles compared in that sample. Exclude all `-ref` profiles because they received key facts and reference answers.
2. Recompute each judgment using [the scorer](../src/dsb/scoring.py) and check the archived score, criteria and harm. Average the two judgments for each conversation.
3. Pool disjoint matched cases from `animals` (8), `mid-run` (7) and `trauma` (10). The `animals-medium-effort` pilot (11) lacks the unassisted Llama profile. Haiku appears only in the two animal pilots. Show these comparisons separately.
4. Use `scoring.aggregate` with 2,000 case resamples. The [aggregate JSON](pilots.json) also contains individual samples and pooled breakdowns by difficulty, severity and timescale. A one-case subgroup has no interval.

The raw `trial --report` command summarizes a whole folder, including other splits and profiles. Its totals differ by design. For new evaluations follow the [reporting protocol](EVALUATING.md) and keep full runs separate from these pilots.
