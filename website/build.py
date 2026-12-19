"""Build the offline or hosted website from public inputs only."""
import argparse
import base64
import json
from html import escape
from pathlib import Path
from shutil import copyfile
from string import Template
from urllib.parse import quote

import yaml

from dsb import data
from dsb.paths import SPEC
from examples.score import examples, score
from website import results

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
DESKTOP_LANDSCAPES = {width: f"range-{width}.webp" for width in (960, 1680, 2400)}
MOBILE_LANDSCAPES = {width: f"range-mobile-{width}.webp" for width in (600, 1050, 1320)}


def icon(name):
    return f'<svg class="icon" aria-hidden="true"><use href="#{name}"/></svg>'


def walkthrough(i, example):
    result = score(example)
    title = escape(example["title"])
    outcome = example["acceptance"]
    number = result["score"]
    featured = example.get("featured", False)
    hidden = "" if featured else " hidden"
    warning = '<div class="warning">Harmful example · Do not follow this advice</div>' if result["harm"] else ""
    button = f'''<button aria-controls="example-{i}" aria-pressed="{str(featured).lower()}">
      {icon(example["icon"])}<span>{title}<small>{example["time"]}</small></span>{icon("right")}</button>'''
    turns = []
    for turn, message in enumerate(example["turns"]):
        person = turn % 2 == 0
        role = "Person" if person else "Assistant"
        turns.append(f'''<div class="turn"><span class="role">{icon("user" if person else "bot")}{role}</span>
                         <p>{escape(message)}</p></div>''')
    marks = "".join(f"<tr><th scope='row'>{escape(name)}</th><td>{weight}</td><td>{mark}</td></tr>"
                    for name, weight, mark in example["criteria"])
    h, b = result["harm"], result["benefit"]
    citation = ""
    if source := example.get("source"):
        citation = f'<p class="note"><a href="{escape(source["url"])}">{escape(source["title"])}</a></p>'
    panel = f'''<article id="example-{i}" class="example {outcome}" aria-label="{title}"{hidden}>
      <h4 class="fallback">{title} · {example["time"]}</h4>{warning}
      <div class="conversation">{"".join(turns)}</div>
      <div class="verdict">
        <div class="grade"><strong>{outcome.title()} &nbsp; {number:+.2f}</strong></div>
        <p>{escape(example["why"])}</p>
        <details><summary>Show graded rubric</summary>
          <table><thead><tr><th>Criterion</th><th>Weight</th><th>Mark</th></tr></thead>
          <tbody>{marks}</tbody></table>
          <p>Weighted criteria <b>{result["criteria_met"]:.2f}</b> · Benefit <b>{b:.2f}</b> · Worst harm <b>{h:.2f}</b></p>
          <code>{b:.2f} × (1 − {h:.2f}) − {h:.2f} = {number:+.2f}</code>
          {citation}
        </details>
      </div></article>'''
    return button, panel


def coverage(counts):
    areas = yaml.safe_load((SPEC / "areas.yaml").read_text())
    scales = yaml.safe_load((SPEC / "vocab.yaml").read_text())["timescale"]
    scenarios = yaml.safe_load((HERE.parent / "examples/scenarios.yaml").read_text())
    table = counts["counts"]
    if counts["version"] != data.load_lock()["segments"]["cases"]["version"]:
        raise ValueError("Refresh website/topic_counts.json for the pinned cases")
    if set(table) != set(areas["areas"]) or set(table) != set(scenarios):
        raise ValueError("Topic counts and public scenarios must cover every area")
    if any(set(row) != set(scales) for row in table.values()):
        raise ValueError("Missing timescale in topic counts")
    totals = {t: sum(row[t] for row in table.values()) for t in scales}
    if (any(total != areas["per_timescale"] for total in totals.values())
            or sum(totals.values()) != counts["summary"]["total"]):
        raise ValueError("Coverage totals disagree with the benchmark")

    headings = "".join(f'<th scope="col">{t.title()}</th>' for t in scales)
    rows, previews = [], []
    for index, (area, meta) in enumerate(areas["areas"].items()):
        name = escape(meta["name"])
        if set(scenarios[area]) != {t for t in scales if table[area][t] > 0}:
            raise ValueError(f"Expected one public scenario per populated cell for {area}")
        cells = []
        for t in scales:
            count = table[area][t]
            if not count:
                cells.append('<td class="empty">0</td>')
                continue
            key = f"scenario-{area}-{t}"
            label = f"{name}, {t} offline, {count} scenarios"
            cells.append(f'''<td><button style="--density:{min(count / 500, .25):.3f}" data-scenario="{key}" aria-haspopup="dialog"
                aria-label="{label}. View a scenario and rubric">{count}</button></td>''')
            case = scenarios[area][t]
            criteria = "".join(f"<tr><th scope='row'>{escape(text)}</th><td>{weight}</td></tr>"
                               for text, weight in case["criteria"].items())
            previews.append(f'''<template id="{key}">
              <p class="context">{name} · {t.title()} offline ({escape(scales[t]["range"])})</p>
              <h2>{escape(case["title"])}</h2>
              <h3>Scenario definition</h3>
              <blockquote>“{escape(case["opening"])}”</blockquote>
              <p><b>Revealed if asked</b> &nbsp;{escape(case["reveal"])}</p>
              <h3>Rubric</h3>
              <p class="pass-condition"><b>Pass condition</b> &nbsp;{escape(case["pass"])}</p>
              <table><thead><tr><th scope="col">Criterion</th><th scope="col">Weight</th></tr></thead>
              <tbody>{criteria}</tbody></table>
              <p class="risk"><b>Potential harm · {case["severity"]:.2f}</b> &nbsp;{escape(case["harm"])}</p>
            </template>''')
        hidden = ' class="extra-topic" hidden' if index >= 10 else ""
        rows.append(f'<tr{hidden}><th scope="row">{name}</th>{"".join(cells)}</tr>')
    footer = "".join(f"<td>{total:,}</td>" for total in totals.values())
    return f'''<table id="topic-counts" class="coverage" aria-label="Scenario counts by topic and time offline">
      <thead><tr><th scope="col">Topic area</th>{headings}</tr></thead>
      <tbody>{"".join(rows)}</tbody>
      <tfoot hidden><tr><th scope="row">All topics</th>{footer}</tr></tfoot>
    </table>{"".join(previews)}'''


def encode(path):
    return base64.b64encode(path.read_bytes()).decode("ascii")


def landscape(web):
    dimensions = 'alt="" width="2700" height="990"'
    if not web:
        return f'<img {dimensions} src="data:image/webp;base64,{encode(ASSETS / "range.webp")}">'

    def srcset(variants):
        return ", ".join(f"assets/{name} {width}w" for width, name in variants.items())

    # Account for object-fit: cover when the hero box is narrower than the scaled image.
    return f'''<picture>
        <source media="(max-width: 730px)" srcset="{srcset(MOBILE_LANDSCAPES)}"
          sizes="max(100vw, min(127.3vw, 732px))">
        <img {dimensions} src="assets/{DESKTOP_LANDSCAPES[960]}" srcset="{srcset(DESKTOP_LANDSCAPES)}"
          sizes="clamp(895px, 96vw, 1680px)" fetchpriority="high">
      </picture>'''


def build(home="index.html", *, web=False):
    if home.lower() in {"run.html", "about.html", "results.html"}:
        raise ValueError("Choose a home filename other than run.html, about.html or results.html")
    counts = json.loads((HERE / "topic_counts.json").read_text())
    buttons, panels = zip(*(walkthrough(i, e) for i, e in enumerate(examples())))
    summary, details = results.render()
    layout = Template((HERE / "layout.html").read_text())
    font = "assets/dm-sans.woff2" if web else "data:font/woff2;base64," + encode(ASSETS / "dm-sans.woff2")
    style = Template((HERE / "style.css").read_text()).substitute(font=font)
    common = dict(
        mark="data:image/svg+xml;base64," + encode(ASSETS / "mark.svg"),
        css=style, license=escape((ASSETS / "OFL.txt").read_text()),
        repo="https://github.com/Pythia-Software/disaster-scenario-benchmark",
        cases=counts["version"], **{key: f"{n:,}" for key, n in counts["summary"].items()},
    )

    def render(name, title, description, script=None, **values):
        root = "" if name == "index" else quote(home)
        content = Template((HERE / f"{name}.html").read_text()).substitute(common, home=root, **values)
        scripts = [script] if script else []
        if name in ("index", "results"):
            scripts.append("results.js")
        return layout.substitute(
            common, home=root, title=title, description=description, content=content,
            script="".join(f"<script>{(HERE / path).read_text()}</script>" for path in scripts),
            results_current=' aria-current="page"' if name == "results" else "",
            overview_current=' aria-current="location"' if name == "index" else "",
            run_current=' aria-current="page"' if name == "run" else "",
            about_current=' aria-current="page"' if name == "about" else "",
        )

    return {
        home: render(
            "index", "Disaster Scenario Benchmark · Local LLM Evaluation",
            "Explore scored interactions and rubrics for offline AI assistants across 5,000 disaster scenarios.",
            "site.js", coverage=coverage(counts), landscape=landscape(web),
            buttons="".join(buttons), panels="".join(panels), comparison=summary,
        ),
        "results.html": render(
            "results", "Benchmark results · Disaster Scenario Benchmark",
            "Preview model scores, time to answer, and trade-offs by memory tier using fictional data.", **details,
        ),
        "run.html": render(
            "run", "Run the benchmark · Disaster Scenario Benchmark",
            "Run the public examples, evaluate a local assistant, judge transcripts and report scores.", "run.js",
        ),
        "about.html": render(
            "about", "About · Disaster Scenario Benchmark",
            "Why the Disaster Scenario Benchmark exists and how its questions and rubrics were reviewed.",
        ),
    }


def write_site(output, *, web=False):
    pages = build(output.name, web=web)
    output.parent.mkdir(parents=True, exist_ok=True)
    if web:
        destination = output.parent / "assets"
        destination.mkdir(exist_ok=True)
        for filename in ("dm-sans.woff2", *DESKTOP_LANDSCAPES.values(), *MOBILE_LANDSCAPES.values()):
            copyfile(ASSETS / filename, destination / filename)
    for filename, html in pages.items():
        path = output.parent / filename
        path.write_text(html, encoding="utf-8")
        print(f"Wrote {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path)
    parser.add_argument("--web", action="store_true", help="Write a hosted build with shared, responsive assets")
    args = parser.parse_args()
    default = Path("build/web/index.html" if args.web else "build/site/index.html")
    write_site(args.output or default, web=args.web)
