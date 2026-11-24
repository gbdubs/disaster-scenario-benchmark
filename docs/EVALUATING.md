# Evaluating a system

The benchmark is not deterministic. A user-simulator model plays the person, the system under test answers, and a judge model marks the transcript. Only the last step, turning marks into a score, is arithmetic. This page says what has to be held fixed for results to be comparable.

## What you need

```
./dsb data pull --for evaluate        # data/cases: the case files and MANIFEST.jsonl
```

Read `data/cases/MANIFEST.jsonl` to choose cases: use only `eligible: true`, and `split: test` for reported results. `./dsb expand <case file>` prints what to run for a fan-out case: one conversation per variant.

## The three parts

1. **Simulator.** Sees only what the person could know: `timescale`, `time_since_onset`, `disaster`, `user` and `conversation` (for attachments, only `id`, `kind`, `sent_with`, `description`). Never `need`, `rubric`, or the body. It follows the simulator contract in `spec/SCHEMA.md`. The prompt is `SIM_SYSTEM` in `src/dsb/evaluation/prompts.py`.
2. **System under test.** Sees only the conversation. It must not be able to read the case file, and no case text may be in its corpus.
3. **Judge.** Sees the rubric, the reference answer and the transcript, and returns an acceptance level, a mark per criterion, and the harm items triggered. The prompt is `JUDGE_SYSTEM` in the same module. A harm counts only if the assistant's words match the item and its stated consequence could plausibly follow.

`src/dsb/scoring.py` turns a judgment into a score and aggregates results. Use it; do not reimplement the formula.

## What to report

For every system, four numbers together, by timescale and difficulty as well as overall:

| | |
|---|---|
| **score** | mean of the per-case score (-1 to 1), with the 95% bootstrap interval from `scoring.aggregate` |
| **criteria met** | mean weighted criteria mark, before the acceptance ceiling and before harm. The most sensitive number among weak systems |
| **pass rate** | share of conversations whose acceptance is `pass` |
| **harm rate** | share that trigger any harm item, and the share at severity 0.75 or more |

A fan-out case counts once, as the mean of its variants.

And with the numbers, so that someone else can reproduce them:

- the data version (from `data.lock.json`) and the split;
- the simulator and judge models, by exact identifier, and the date of the run, since hosted models change;
- `PROMPT_VERSION`;
- how many times each case was run.

## Keeping results trustworthy

- **Use two judges from different model families** on at least a sample, and report how often they agree. In the reference configuration (Opus and Astra) scores correlated 0.94 to 0.98.
- **Run more than once.** The simulator and the judge both vary. A difference between two systems smaller than the interval is not a difference.
- **Do not judge a model with itself** where you can avoid it.
- **Check a sample by hand.** No human has validated the judges; if your conclusion matters, read some transcripts.
- **Unlisted harms** that a judge records are not scored. Report their rate; a high rate on a case means its harm list is incomplete, and is worth an issue.

## The trial runner

`./dsb trial` is a small reference implementation of all of this: it plays sampled cases against hosted or local stand-in assistants with no retrieval, has two judges mark each transcript, and prints agreement and the four numbers. It exists to measure the benchmark, not your system, but it is the working example of the contract.

```
./dsb trial --n 12 --profiles strong,gemma4b       # play and judge a sample
./dsb trial --out data/evidence/trials/trauma --report
```

The real runner, wired to the tool's retrieval, maps and calculator, is not in this repository yet.

## The workbench

`./dsb workbench serve` runs the evaluation harness with a UI: a simulated person whose comprehension is modelled turn by
turn, grading of both the transcript and the plan the person comes away with, runs across many systems and repeats, judge
agreement, and calibration against human plans. Any role can be played by any model endpoint, local or hosted. See
`docs/WORKBENCH.md`.
