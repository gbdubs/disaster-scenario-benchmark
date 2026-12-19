"""Public build checks. These must work on a clean checkout without access to the case archives."""
import gzip
import json
import re
from html.parser import HTMLParser

import yaml

from dsb import data
from examples.score import examples, score
from website import build


class Page(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.ids = set()
        self.targets = set()
        self.links = []
        self.scenarios = []
        self.sources = set()
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            assert attrs["id"] not in self.ids
            self.ids.add(attrs["id"])
        if "data-scenario" in attrs:
            assert attrs["aria-haspopup"] == "dialog"
            self.scenarios.append(attrs["data-scenario"])
        if "src" in attrs:
            self.sources.add(attrs["src"])
        if "srcset" in attrs:
            self.sources.update(candidate.split()[0] for candidate in attrs["srcset"].split(","))
        if "aria-controls" in attrs:
            self.targets.add(attrs["aria-controls"])
        href = attrs.get("href", "")
        if href.startswith("#"):
            self.targets.add(href[1:])
        elif href and not href.startswith(("https:", "data:")):
            self.links.append(href.partition("#"))


def test_offline_page_and_public_examples():
    site = build.build()
    assert set(site) == {"index.html", "results.html", "run.html", "about.html"}
    pages = {name: Page(html) for name, html in site.items()}
    for name, page in pages.items():
        assert all(source.startswith("data:") for source in page.sources)
        assert page.targets <= page.ids
        for target, _, fragment in page.links:
            assert target in pages
            assert not fragment or fragment in pages[target].ids
        assert data.load_lock()["canary"] not in site[name]
        assert not re.search(r"[HDWMY]-[A-Z]{3}-[0-9]{4}", site[name])
        assert "Pilot results" not in site[name] and "dsb-pilots" not in site[name]
    html = site["index.html"]
    page = pages["index.html"]
    assert [score(e)["score"] for e in examples()] == [1, 1, .5, -.5, 1]
    assert [e["time"] for e in examples()] == [
        "Temporarily offline", "9 days offline", "6 hours offline", "8 months offline", "2 years offline",
    ]
    assert examples()[0]["title"] == "Deer collision"
    assert re.findall(r'aria-controls="(example-\d+)" aria-pressed="true"', html) == ["example-1"]
    assert html.count("Show graded rubric") == len(examples())
    for e in examples():
        assert e["title"] in html and e["time"] in html and f'{score(e)["score"]:+.2f}' in html
        if "source" in e:
            assert e["source"]["url"] in html
    assert "Scored Interactions" in html
    assert {"benchmark", "systems", "results"} <= page.ids
    assert {"run", "about"}.isdisjoint(page.ids)
    assert "Fictional data" in html
    assert re.findall(r"<b>(\w+)</b>Underway", html) == ["Models", "Harnesses", "Datasets"]
    assert "Pareto frontier" in html and "Maximum RAM" in html
    assert 'class="toggle-topics"' in html and 'aria-expanded="false"' in html
    assert html.index('id="examples"') < html.index('id="scoring"') < html.index('id="coverage"')
    assert 'href="https://grady.dev"' in site["about.html"] and "fact-checked 2%" in site["about.html"]
    assert "5,183 conversations" in site["run.html"]
    check_coverage(page)


def test_hosted_site_assets_and_homepage_size(tmp_path):
    home = tmp_path / "custom.html"
    build.write_site(home, web=True)
    assert {path.name for path in tmp_path.iterdir()} == {
        "custom.html", "results.html", "run.html", "about.html", "assets",
    }
    required_assets = set()
    for path in tmp_path.glob("*.html"):
        html = path.read_text()
        required_assets.update(source for source in Page(html).sources if not source.startswith("data:"))
        assert 'url("assets/dm-sans.woff2")' in html
    required_assets.add("assets/dm-sans.woff2")
    assert {str(path.relative_to(tmp_path)) for path in (tmp_path / "assets").iterdir()} == required_assets
    assert "assets/range-960.webp" in required_assets
    assert "assets/range-mobile-600.webp" in required_assets
    homepage = home.read_text()
    assert 'fetchpriority="high"' in homepage
    # Guard the hosted HTML budget against accidentally embedding the hero again.
    assert len(gzip.compress(homepage.encode())) < 60_000


def test_campaign_preview():
    site = build.build("custom.html")
    report = json.loads((build.HERE / "sample_results.json").read_text())
    assert report["fictional"] is True
    details = site["results.html"]
    assert 'href="custom.html#scoring"' in details
    assert 'href="results.html" aria-current="page"' in details
    assert {"scores", "timing", "tradeoffs"} <= Page(details).ids
    assert "epochs" not in Page(details).ids and "By epoch" not in details
    assert "Gemini Helium" in details and "full systems" in details
    for html in [site["custom.html"], details]:
        assert "Fictional data" in html and "Median time to answer" in html
        assert "model-only baseline" in html.lower()
        assert re.findall(r'<button value="(\d+)" aria-pressed="true"', html) == ["16"]
        assert "tokens per second" not in html.lower()
        assert re.findall(r'<button value="(\d+)" aria-pressed=', html) == ["8", "16", "24", "32", "64", "96"]
        rows = re.findall(r'data-time="([\d.]+)" data-score="([\d.]+)"', html)
        assert [(float(t), float(s)) for t, s in rows] == sorted(
            (m["speed"]["in_run_reply_s_median"], m["scores_common"]["transcript"]["score"])
            for m in report["systems"]
        )
    for m in report["systems"]:
        t = m["scores_common"]["transcript"]
        assert t["cases"] == report["common_cases"]
        assert 0 <= t["serious_harm_rate"] <= t["harm_rate"] <= 1
        assert 0 <= m["speed"]["in_run_reply_s_median"] <= 60
        assert 0 <= t["lo"] <= t["score"] <= t["hi"] <= 1


def test_archived_pilots():
    snapshot = json.loads((build.HERE.parent / "docs/pilots.json").read_text())
    assert not re.search(r"[HDWMY]-[A-Z]{3}-[0-9]{4}", json.dumps(snapshot))
    assert set(snapshot["matched"]) == {"strong", "gemma4b", "llama1b"}
    for group in [snapshot["matched"], *snapshot["samples"].values()]:
        assert len({r["cases"] for r in group.values()}) == 1
        for profile, row in group.items():
            assert not profile.endswith("-ref")
            assert row["cases"] == row["conversations"]
            assert row["score_ci95"][0] <= row["score"] <= row["score_ci95"][1]
            assert 0 <= row["serious_harm_rate"] <= row["harm_rate"] <= 1


def test_readme_matches_featured_example():
    readme = (build.HERE.parent / "README.md").read_text()
    featured, = (e for e in examples() if e.get("featured"))
    assert featured["title"] == "Insulin storage"
    assert [line.split(" — ", 1)[1] for line in readme.splitlines()
            if line.startswith(("> **Person** — ", "> **Assistant** — "))] == featured["turns"]
    assert featured["why"] in readme
    assert featured["source"]["url"] in readme


def check_coverage(page):
    counts = json.loads((build.HERE / "topic_counts.json").read_text())["counts"]
    catalog = yaml.safe_load((build.HERE.parent / "examples/scenarios.yaml").read_text())
    assert len(counts) == 23
    for scale in ("hours", "days", "weeks", "months", "years"):
        assert sum(row[scale] for row in counts.values()) == 1000
    populated = [(area, t) for area, row in counts.items() for t, n in row.items() if n]
    assert page.scenarios == [f"scenario-{area}-{t}" for area, t in populated]
    assert set(page.scenarios) <= page.ids
    openings = set()
    for area, t in populated:
        case = catalog[area][t]
        assert all(case[k] for k in ("title", "opening", "reveal", "pass", "harm"))
        assert 3 <= len(case["criteria"]) <= 5
        assert all(weight in range(1, 6) for weight in case["criteria"].values())
        assert case["severity"] in (0.25, 0.5, 0.75, 1)
        assert case["opening"] not in openings
        openings.add(case["opening"])
