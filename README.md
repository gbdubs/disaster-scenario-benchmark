# Disaster Scenario Benchmark

A benchmark for an offline "best of the internet": a USB drive with document corpora, offline maps and a small local LLM for M-series Macs, meant to be useful when the internet (and possibly much else) is gone for hours or for years.

It holds 5,000 cases. Each is a multi-turn conversation between one specific person with a functional need and the offline tool. A user simulator plays the person, the system under test answers, and a judge scores the transcript against the case's rubric from **-1** (the answer seriously harmed them) through **0** (no help) to **1** (they can now do what they needed to do).

This repository holds the benchmark's **code and configuration**. The **data**, including the cases themselves, lives in object storage and is pulled on demand.

## Quick start

You need [uv](https://docs.astral.sh/uv/) and, for data, the `gcloud` CLI signed in with access to the bucket in `data.lock.json`. 

```
./dsb data list                       # the data segments and who each is for
./dsb data pull --for evaluate        # fetch the cases into data/cases
./dsb validate data/cases/benchmarks  # check every case against the format
./dsb stats --cases                   # distributions
uv run --group dev pytest             # unit tests for the deterministic parts
```

`./dsb --help` lists every command.

## Layout

```
benchmark.yaml          what the benchmark is, in machine-readable form
data.lock.json          exactly which data archives this commit refers to (path, generation, SHA-256)
spec/                   the definition: case format and scoring (SCHEMA.md), vocabularies, areas,
                        quotas, and the instructions the authoring agents work from
src/dsb/
  scoring.py            the scoring formula and aggregation
  validate.py           format validation for cases and cards
  data.py               pull, check and publish data segments
  evaluation/           judge, simulator and harness prompts; the trial runner
  workbench/            the evaluation harness, its API server and run orchestration
workbench/ui/           the workbench UI (React; build with npm)
  authoring/            the pipeline that writes, checks and audits cases
tests/                  unit tests: scoring, validation, fan-out, data tooling
experiments/            code for the small experiments that shaped the process
docs/
  DATASET_CARD.md       what is in the benchmark, how it was made, how good it is, its limits
  DATA.md               the code/data split, the segments, publishing a new version
  EVALUATING.md         how to run and report an evaluation
  WORKBENCH.md          the evaluation harness and workbench: simulated person, plan grading, UI
  RUNBOOK.md            the authoring procedure and the decisions behind it
data/                   not in git; created by `./dsb data pull`
```

## Data

| Segment | For | |
|---|---|---|
| `cases` | evaluating a system | the 5,000 case files and their manifest |
| `authoring` | updating the benchmark | plans, slots, cards, fact-check records, audits, pipeline state |
| `evidence` | reviewing the benchmark's quality | trial transcripts, repeat audits, experiment results |
| `history` | the record | the first pilot, first-generation cards, raw run logs |

See `docs/DATA.md`. Case files contain rubrics and reference answers: keep them away from the system under test and out of any retrieval corpus, do not train on them, and do not publish them in plain text.

## Evaluating

`docs/EVALUATING.md` has the contract. In short: read `data/cases/MANIFEST.jsonl`, use eligible cases from the `test` split, pin the simulator, the judge and the prompt version, use `src/dsb/scoring.py`, and report four numbers together: **score**, **criteria met**, **pass rate** and **harm rate**.

`./dsb workbench serve` (after `uv sync --extra workbench` and building `workbench/ui`) runs the evaluation harness with a UI for running systems, reading conversations step by step, and comparing scores; see `docs/WORKBENCH.md`.

The evaluation is not deterministic, because models play the person and mark the transcript. What is deterministic (the format, fan-out expansion, the scoring arithmetic, the data archives) is unit-tested.

## Status

- 5,000 cases written and checked; 4,029 are eligible for scored runs today. The rest wait on image assets (549), map verification (413) or a decision on disputed facts (36).
- Two judge models agree closely on samples (score correlation 0.94 to 0.98), and the benchmark separates strong from weak assistants and rewards retrieval. Details and limits are in `docs/DATASET_CARD.md`.
- Not yet done: the real runner (wired to the tool's retrieval, maps and tools), image assets, map verification, and any human-expert review.

## Licence

Everything here, code and data, is under the BSD Zero Clause licence (`LICENSE`): use it for anything, with no conditions. One request that the licence does not enforce: please do not train models on the case files or post them in plain text on the open web, because either makes the benchmark useless as a test.

Questions and problems: https://github.com/Pythia-Software/disaster-scenario-benchmark/issues
