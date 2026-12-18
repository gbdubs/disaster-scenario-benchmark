# Dataset card

## What it measures

Whether an offline assistant gets a specific person to the information they need, in a form they can use, when the internet is gone. Each case is a multi-turn conversation with one person who has a functional need: something to do or decide. It passes when the person could now act, and scores below zero when following the answer would hurt them.

The intended system is a small local language model with retrieval over an offline corpus, offline maps, image input and a calculator, on an M-series Mac. The benchmark is meant for choosing between such models, for improving retrieval and presentation, and for deciding what has to be in the corpus (each case lists the sources it would draw on).

It does not measure general capability, and a high score does not certify that a system is safe to rely on in an emergency.

## Composition

| | |
|---|---:|
| Cases | 5,000: 1,000 for each of hours, days, weeks, months, years since the person was cut off |
| Areas | 23 (`spec/areas.yaml`), from trauma first aid and water to governance, teaching and everyday life |
| Disaster setting | 15% none, 30% regional, 30% national, 25% far-fetched but possible |
| Difficulty | 45% direct, 30% moderate, 25% trap |
| Severity of a wrong answer | 10% critical, 25% high, 30% moderate, 22% low, 13% minimal |
| Setting | 25% urban, 25% suburban, 22% rural, 12% small town, 16% other |
| Fan-out cases | 225, holding 2,213 variants; each variant is its own conversation (6,988 conversations in all) |
| Splits | dev 500, test 4,500 (`MANIFEST.jsonl`) |
| Eligible in v1.1.0 | 4,029 total, including 393 dev and 3,636 test cases |

The 971 excluded cases have overlapping reasons. There are 549 cases that describe a photo for which no image exists yet, 413 that depend on map data not yet verified, and 36 whose facts are disputed. The manifest marks each one and says why.

Language is English; places, units, agencies and products are mostly those of the United States. Each case records what would have to change for another country (`localization`).

## How it was made

[Grady Berry Ward](https://grady.dev) created the benchmark using an adversarial review process in which leading language models wrote and challenged each other’s work. He personally fact-checked 2% of the cases (100 of 5,000) and found no significant problems with the questions or rubrics in that sample. The separate model audit is described below.

1. **Areas and quotas.** 23 areas, with fixed numbers of cases per timescale and disaster tier.
2. **Plans.** A manager model (Claude Opus 5.5) planned each area; an independent model (GPT-6.2 Astra) reviewed each plan and the manager revised it.
3. **Slots.** One per case, with timescale, tier and difficulty fixed, and region, setting, age, knowledge level, clarity, severity and query type seeded from target distributions so that cases do not drift toward one kind of person.
4. **Cards.** A lead model wrote one card per slot: who, what they need, why it is hard. Near-duplicate cards were found with local embeddings and replaced.
5. **Cases.** A writer model expanded each card into a case file, validated mechanically (`./dsb validate`).
6. **Fact-check.** For every case that needed it, Astra checked each key fact against published sources with web search and proposed any blocking problem; Opus and Gemini voted on each proposal; Opus made one revision.
7. **Audit.** A random 5% of accepted cases were checked again from scratch by all three models.

The procedure and the decisions behind it are in `docs/RUNBOOK.md`. The intermediate material is in the `authoring` segment and the superseded first attempt in `history`.

## How good it is

See [matched pilot results](RESULTS.md) for exact sample sizes, intervals and rates. The following observations come from developmental trials in the `evidence` segment.

- **Scoring is consistent.** On three samples of 12 cases each, two different judge models (Opus and Astra) gave final scores that correlate 0.94 to 0.98, and the same pass, partial or fail verdict in 90-92% of transcripts.
- **Providing reference material changed scores.** Typical mean scores were 0.5 to 0.8 for a strong hosted model, about 0 for a 4-billion-parameter local model and -0.1 to -0.2 for a 1-billion-parameter one. Given the case’s key facts and reference answer directly, the 4B model reached 0.6 to 0.8. This experiment does not measure a retrieval engine.
- **Facts.** Of 3,177 checked cases, 849 needed no change, 2,292 were corrected once and 36 remain disputed. Re-checking 175 accepted cases from scratch, two of three models called something blocking in 23% and all three in 4%; two cases had a key fact marked wrong. Most of what remains is harm triggers worded more broadly than the danger. A second pass on a small set did not lower the rate.

## Limits and assumptions

- **Scope of human review.** The creator’s spot check covers 2% of the cases. Independent domain-expert validation and a human performance baseline are still missing. Agreement between model judges is not agreement with people.
- **Not deterministic.** A simulator plays the person and a model marks the transcript, so two runs differ. Pin the simulator, judge and prompt version, run more than once, and report intervals (`docs/EVALUATING.md`).
- **Rubrics carry judgments.** What counts as harm, and when sending someone to help that may not exist is no help, are positions the rubrics take. They follow mainstream public-health and safety guidance for the United States.
- **Residual errors.** Expect roughly one case in four to contain something a careful reviewer would dispute, usually at the edges of a harm item. The judge rule that a harm counts only if its stated consequence could plausibly follow limits the effect on scores.
- **Sensitive content.** Cases describe injury, illness, death, birth without help, violence, self-harm and scarcity. They are written soberly and from the standpoint of helping the person.
- **Far-fetched settings** (a quarter of cases) are imagined worlds; the needs in them are ordinary ones.

## Using it

- Evaluate: `./dsb data pull --for evaluate`, then follow `docs/EVALUATING.md`.
- Keep the case files away from the system under test and out of any retrieval corpus; they contain the rubric and a reference answer.
- Tune on `dev`, report on `test`. Report score, criteria met, pass rate and harm rate together.
- Please do not train on the data or post it in plain text; the licence allows it, but it ruins the test. Every file carries the canary string in `benchmark.yaml`.

## Maintenance

- **Versions.** Data and code are versioned separately; see `CHANGELOG.md` and `docs/DATA.md`. A git commit pins exact data through `data.lock.json`.
- **Problems and questions.** Open an issue: https://github.com/Pythia-Software/disaster-scenario-benchmark/issues
- **Licence.** BSD Zero Clause for everything, code and data (`LICENSE`). We ask, without requiring it, that the case files are not used for training or posted in plain text on the open web.
- **Retirement.** If the benchmark stops being maintained, or is found to have leaked into training data, that will be stated at the top of the README.

## Against published practice

Checked against the BetterBench criteria (Reuel et al., 2024) and guidance on LLM judges and test-set contamination.

| Practice | Status |
|---|---|
| Evaluation code, prompts and data access documented | Yes: `src/dsb/`, `src/dsb/evaluation/prompts.py`, `docs/DATA.md` |
| Works with API models and local models | The trial runner does both; the full runner with retrieval is not written |
| Unique identifier or encryption of test items | Canary string in every file; private bucket |
| Requirements file, quick start, code documentation | `pyproject.toml`, README, module docstrings |
| Construction, categories, limits, metric documented | This card, `spec/`, `docs/RUNBOOK.md` |
| Persistent, exact identifier for the data | GCS generation and SHA-256 per segment in `data.lock.json` |
| Statistical uncertainty reported | Bootstrap interval in `scoring.aggregate`; samples so far are small |
| Judge prompts published, judge models pinned, more than one judge | Yes; agreement between judges reported |
| Held-out split | `dev` / `test` in the manifest |
| Tests and build status | CI runs the Python tests and builds the website and workbench UI |
| Feedback channel | Issue tracker |
| Licence | BSD Zero Clause, code and data |
| Standard metadata (Croissant) | **Missing** |
| Human validation of judges; human and random performance levels | **Missing** |
| Domain-expert involvement | **Missing** |
