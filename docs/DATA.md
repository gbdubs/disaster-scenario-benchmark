# Code and data

**Git holds code and configuration. Object storage holds data.** Nothing under `data/` is committed.

| In git | In GCS (pulled into `data/`) |
|---|---|
| `spec/`: the case format, vocabularies, areas, quotas, role instructions | the 5,000 case files and their manifest |
| `src/dsb/`: validation, scoring, data tooling, authoring pipeline, trial runner, judge and simulator prompts | plans, slots, cards, fact-check records, audits, pipeline state |
| `tests/`, `experiments/` (code), `docs/`, `benchmark.yaml` | trial transcripts, experiment results |
| `data.lock.json`: which archive, exactly, each segment is | superseded material and raw run logs |

The public [pilot snapshot](pilots.json) contains only version numbers, counts and aggregate metrics. It is reproducible from the two pinned archives. The [topic table](../website/topic_counts.json) counts manifest rows by area and timescale. Its [illustrative scenarios](../examples/scenarios.yaml) are written separately for the public site.

The rule of thumb: if a person wrote it to define *how* the benchmark works, it is code or configuration. If a model or a run produced it, or it is a benchmark item, it is data.

## Segments

Data is split by what it is needed for, one zip archive per segment:

| Segment | Needed to | Contents | Size |
|---|---|---|---:|
| `cases` | **evaluate** a system | `benchmarks/<timescale>/<AREA>/*.md`, `MANIFEST.jsonl`, `README.md` | 32 MB |
| `authoring` | **update** the benchmark (with `cases`) | `areas/` (plans, reviews, slots, cards), `reviews/` (fact-checks, audits), `pipeline/` (ledger, selection, reports, disputed list) | 9 MB |
| `evidence` | **review** the benchmark's quality (with `cases`) | `trials/`, `audits/`, `experiments/` | 1 MB |
| `history` | keep the record | `pilot-v2/`, `first-generation/`, `run-logs/` | 78 MB |

`data/cases/MANIFEST.jsonl` has one line per case: its classification, whether it is `eligible` for scored runs (and if not, why), its `split` (`dev` or `test`), the corpora it would draw on (`knowledge_sources`) and the file's SHA-256. Runners should read the manifest instead of walking the directory.

## The CLI

```
./dsb data list                  segments, who they are for, what is published
./dsb data status                what is on this machine and whether it matches what is published
./dsb data pull cases            download, verify and unpack a segment into data/cases
./dsb data pull --for evaluate   ...or by use: evaluate (cases), update (cases + authoring),
                                 review (cases + evidence), all
./dsb data pull cases --dest /somewhere/else
./dsb data path cases            where a segment is locally
./dsb data verify                the pinned objects still exist in the bucket and match
```

`pull` checks the archive's SHA-256 before unpacking, and refuses to replace a local segment that has unpublished changes unless you pass `--force`.

It uses the `gcloud storage` command, so you need gcloud installed and an account with read access to the bucket named in `data.lock.json`.

## How a segment is pinned

`data.lock.json` records, for each segment, the object path, its GCS **generation**, the archive's **SHA-256**, a hash of the unpacked tree, the size, the file count and the version. A git commit therefore names exactly one state of the data. Archives are built deterministically (sorted entries, fixed timestamps), so the same contents always give the same bytes.

Published versions are never overwritten: every version has its own object (`cases/cases-1.0.0.zip`), and the lock file keeps the history.

## Publishing a change

```
./dsb data pull --for update                 # start from what is published
...                                          # change cases, run the pipeline, etc.
./dsb validate data/cases/benchmarks         # everything still valid
./dsb data status                            # shows which segments are `modified`
./dsb data publish cases authoring --version 1.2.0 --message "what changed"
uv run python scripts/topic_counts.py
uv run python scripts/pilot_results.py        # after pulling matching evidence and reviewing compatibility
# Review the results, update benchmark.yaml and CHANGELOG.md, then commit the pins and public files.
```

`publish` rebuilds the manifest, makes sure every case file carries the canary line, uploads only the segments whose contents changed, and updates the lock file. Version numbers: change the first number when scores would not be comparable with the previous version (cases added, removed or re-scored in bulk); the second for corrections to individual cases; the third for changes that cannot affect a score.

## Keeping the test honest

- Case files contain rubrics and reference answers. They must never be readable by the system under test, and must never go into a retrieval corpus.
- Every case file and every segment README carries a canary string. You can search a training corpus for it to locate possible copies. The string also appears in the public `data.lock.json` and `benchmark.yaml`, so a model reproducing it alone does not establish that it saw the cases.
- The data is BSD0-licensed, so nothing forbids redistribution. Even so, do not post the case files in plain text on the open web or train on them: the archives are zips, and the bucket is private for now, to keep the cases out of training crawls.
- Tune on `dev` (500 cases: 100 from each timescale, spread across difficulty). Report on `test` (4,500).
