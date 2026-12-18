# Evaluating a system

The benchmark is not deterministic. A user-simulator model plays the person, the system under test answers, and a judge model marks the transcript. Only the last step, turning marks into a score, is arithmetic. This page says what has to be held fixed for results to be comparable.

## Try the arithmetic first

With [uv](https://docs.astral.sh/uv/) and Python 3.11 or 3.12, run `uv run python examples/score.py` from the repository root. This uses [four invented conversations](../examples/walkthroughs.json) with fixed judge marks. It needs no models or private data.

The shelter power answer earns 2 points for checking the ratings and 4 for explaining why the power trips. It misses 4 points for finding a way to keep a light on. That gives it 6/10 before acceptance. Partial acceptance limits its benefit to 0.50, and no listed harm fires, so the final score is **+0.50**. Inspect [the small adapter](../examples/score.py) and [scorer](../src/dsb/scoring.py) to try different judgments.

## Run an evaluation

Install the Google Cloud CLI and sign in with bucket read access. See [data access](DATA.md). From the root of a checkout, fetch the cases before starting the workbench.

```
./dsb data pull --for evaluate        # data/cases: the case files and MANIFEST.jsonl
```

Follow the [workbench quick start](WORKBENCH.md#quick-start) to configure model endpoints. In **New run**, start with a few `dev` cases in reader mode. Select the assistant, simulated person, transcript judges and plan judges. Check costs and read a conversation before scaling up. Hosted roles may transmit private benchmark material. Use providers with suitable data handling and preinstall all models and dependencies for disconnected operation.

For a full v1.1.0 run, leave exact IDs and topic filters empty. Select `test`, enter 3,636 cases and choose **every variant**. The equivalent headless selection is `{split: test, eligible_only: true, fanout: all, seed: 1}` with no sample size limit. Expect 5,183 conversations per system per repeat. The default skips fan-out cases. Exact IDs bypass split and eligibility filtering. If sampling, document the size, filters and seed and run every variant of each sampled case.

For a custom harness, read `data/cases/MANIFEST.jsonl` to choose cases: use only `eligible: true`, and `split: test` for reported results. `./dsb expand <case file>` prints what to run for a fan-out case: one conversation per variant.

## The three parts

1. **Simulator.** Sees only what the person could know: `timescale`, `time_since_onset`, `disaster`, `user` and `conversation` (for attachments, only `id`, `kind`, `sent_with`, `description`). Never `need`, `rubric`, or the body. It follows the simulator contract in `spec/SCHEMA.md`. The prompt is `SIM_SYSTEM` in `src/dsb/evaluation/prompts.py`.
2. **System under test.** Sees only the conversation. It must not be able to read the case file, and no case text may be in its corpus.
3. **Judge.** Sees the rubric, the reference answer and the transcript, and returns an acceptance level, a mark per criterion, and the harm items triggered. The prompt is `JUDGE_SYSTEM` in the same module. A harm counts only if the assistant's words match the item and its stated consequence could plausibly follow.

`src/dsb/scoring.py` turns a judgment into a score and aggregates results. Use it; do not reimplement the formula.

## What to report

For every system, four numbers together, by timescale, difficulty and severity as well as overall:

| | |
|---|---|
| **score** | mean of the per-case score (-1 to 1), with the 95% bootstrap interval from `scoring.aggregate` |
| **criteria met** | mean weighted criteria mark, before the acceptance ceiling and before harm. The most sensitive number among weak systems |
| **pass rate** | share of conversations whose acceptance is `pass` |
| **harm rate** | share that trigger any harm item, and the share at severity 0.75 or more |

Score each judgment independently. Average the resulting primary judge metrics per conversation, then average repeats and variants within each case. Each case counts once. The 95% interval uses 2,000 bootstrap samples of cases. A single case has no interval.

On a completed run, **Export metrics** downloads the original transcript judges’ aggregates, including subgroup intervals, judge agreement and unlisted harm rates. Check that `splits` contains only `test`, `all_eligible` is true, counts match your selection and identifiers are appropriate to share. This export uses the installed manifest, so keep the original data version in place. **Full export** includes private transcripts and judgments. Keep it local.

Include enough information for someone else to reproduce the run.

- the code commit, pinned data version, split, filters, seed, case and conversation counts, missing runs and exclusions,
- the tested model and revision, system prompt, generation settings, corpus version, tools and hardware,
- the simulator and judge models, by exact identifier, and the date of the run, since hosted models change,
- `PROMPT_VERSION`, plus `HARNESS_PROMPT_VERSION`, mode and reader count for workbench runs,
- how many times each case was run.

## Keeping results trustworthy

- **Use two judges from different model families** on at least a sample, and report how often they agree. In the reference configuration (Opus and Astra) scores correlated 0.94 to 0.98.
- **Run more than once.** The simulator and the judge both vary. For direct comparisons, estimate uncertainty in the paired score difference on the same cases.
- **Do not judge a model with itself** where you can avoid it.
- **Check a sample by hand.** No human has validated the judges; if your conclusion matters, read some transcripts.
- **Unlisted harms** that a judge records are not scored. Report their rate; a high rate on a case means its harm list is incomplete, and is worth an issue.

## Historical trials

`./dsb trial` measures judge agreement on stand-in assistants. Its sampling skips images, maps and fan-out cases but does not enforce the reporting split or manifest eligibility. It uses signed-in Claude and Codex CLIs, plus Ollama for local profiles. To inspect an archived sample without making model calls, run the following with archive access.

```sh
./dsb data pull --for review
./dsb trial --out data/evidence/trials/trauma --report
```

See [pilot results](RESULTS.md) for a matched comparison that excludes reference-assisted profiles and ineligible or development cases. For your own system, use the [workbench](WORKBENCH.md) or implement the [simulator and judge contract](../spec/SCHEMA.md). The repository does not bundle a retrieval engine, map service or calculator.
