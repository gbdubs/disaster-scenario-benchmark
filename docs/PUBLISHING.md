# Publishing the benchmark

## Build and review the offline website

From the repository root, use [uv](https://docs.astral.sh/uv/) with Python 3.11 or 3.12.

```sh
uv run --group dev pytest -q
uv run python examples/score.py
uv run python -m website.build
```

Open `build/site/index.html` locally or serve that folder with `python3 -m http.server 8000 --bind 127.0.0.1 --directory build/site`. Keep `index.html`, `results.html`, `run.html` and `about.html` together. Each page embeds its own assets and works offline. The build needs no cloud credentials, models, Node or private case files. A custom home page path may follow `website.build`. The other three pages are written beside it.

For a preview of the hosted version, build with `uv run python -m website.build --web` and serve `build/web`. Keep the `assets/` directory beside the HTML files so the pages can share the font and the homepage can load a landscape sized to the screen.

- Edit the [shared layout](../website/layout.html), [home page](../website/index.html), [results page](../website/results.html), [Run guide](../website/run.html), [About page](../website/about.html), [styles](../website/style.css) and [interactions](../website/site.js) in source. The template uses Python string substitution. The landscape is an original illustration. To revise the lake house, edit [cabin.svg](../website/assets/cabin.svg), then run `uv run website/landscape.py` to regenerate the full offline illustration and the responsive WebP assets. Site builds use the checked-in images.
- Edit [the public examples](../examples/walkthroughs.json) independently of the benchmark. Their dialogue and judge marks are fictional. The [example adapter](../examples/score.py) passes each judgment to the real scorer during the build.
- Refresh [topic counts](../website/topic_counts.json) with `uv run python scripts/topic_counts.py` after pulling pinned cases. Counts cover all manifest rows, including ineligible cases, once per case. The [public scenario previews](../examples/scenarios.yaml) are independent illustrations. Maintain one per populated cell, with a question, hidden context, pass condition, weighted criteria and potential harm. Keep private case material out of these previews.
- Review the manifest totals, eligible splits and conversation count against the Run guide, dataset card and README. The build checks the case version against the lock. [Archived trials](RESULTS.md) are maintained separately and do not feed the site.
- The homepage and Results page share [fictional aggregates](../website/sample_results.json), a subset of the campaign summary. [results.py](../website/results.py) builds the tables and [results.js](../website/results.js) filters them by Mac memory tier. Scores use `scores_common` for the same cases across models. The chart uses `speed.in_run_reply_s_median` (seconds per reply during the run). Keep `speed.single_stream_reply_s` (mean seconds in the separate solo test) distinct.
- Keep the fictional data labels until reviewed aggregates replace the examples. Update the Models, Harnesses and Datasets statuses on the homepage and verify the judge and model-only scope on the Results page against the campaign settings. Never publish a raw campaign report. Before switching to measurements, check for missing timings, incomplete epochs and differing case sets, adjust the example chart ranges (0–60 seconds and 0–1 score) to cover the data, and document the hardware, settings and run scope.
- Open the site offline. Check all five interactions, the default insulin selection, RAM filters on the sample chart, scoring details, topic expansion and collapse, scenario dialogs (including keyboard dismissal), mobile navigation between pages and the guide’s copy buttons. Only outbound links require connectivity.

## Before release

1. Confirm the intended audience for the repository and the data archives separately. The GitHub links assume the changes are on `main` and the audience can read that repository. If it stays private, supply a public contact or access route before launching to outside readers. The 0BSD license does not grant bucket access.
2. For a new result, follow [the evaluation protocol](EVALUATING.md). Include the code commit, exact version and scope. Keep the aggregate metrics and method description together. Review any identifiers for private information.
3. Check that only intended source and public aggregates are tracked. Keep archives, case text, transcripts, model calls, raw exports, local databases, generated prompts and credentials out of the release. Check repository history separately before making an existing private repository public.
4. The [tests workflow](../.github/workflows/tests.yml) builds a downloadable offline `benchmark-site` artifact. On a push to `main` or a manual run on `main`, it publishes the four generated HTML files and their assets from `build/web` to GitHub Pages after both test jobs pass. Keep the source set to GitHub Actions and manage the custom domain under Settings → Pages. Never serve the repository root or the workbench as the public site.
5. Verify the published site with an account that has the intended reader’s access. Test the repository, issue tracker, guide and source links. Announce data availability and any restrictions explicitly.
