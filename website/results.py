"""Render public, fictional campaign aggregates. No workbench database is needed."""
import json
from html import escape
from pathlib import Path
from string import Template

HERE = Path(__file__).resolve().parent


def interval(stats):
    """A dot and a 95% interval on the same scale for every row."""
    lo, hi, score = (stats[key] for key in ("lo", "hi", "score"))
    return f'''<span class="interval" aria-hidden="true" style="--lo:{lo:.2%};--hi:{hi:.2%};--mean:{score:.2%}"></span>
               <span>{lo:.2f}–{hi:.2f}</span>'''


def report_table(title, columns, systems, cells):
    headings = "".join(f'<th scope="col">{col}</th>' for col in ["Model", "Fits", *columns])
    rows = []
    for model in systems:
        tier = model["tier_gb"]
        values = "".join(f"<td>{cell}</td>" for cell in cells(model))
        rows.append(f'''<tr data-tier="{tier}"><th scope="row">{escape(model["label"])}</th>
                     <td>{tier} GB</td>{values}</tr>''')
    return f'''<div class="report-table" role="region" aria-label="{title}" tabindex="0">
        <table><thead><tr>{headings}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'''


def score_cells(model):
    scores = model["scores_common"]
    t = scores["transcript"]
    yield f'<b>{t["score"]:.2f}</b>'
    yield interval(t)
    yield f'{scores["plan"]["score"]:.2f}'
    yield f'{scores["adjusted"]["score"]:.2f}'
    for key in ("criteria_met", "pass_rate", "harm_rate", "serious_harm_rate"):
        yield f"{t[key]:.0%}"
    yield f'{model["speed"]["in_run_reply_s_median"]:.1f} s'


def time_cells(model):
    speed = model["speed"]
    return (
        f'{speed["in_run_reply_s_median"]:.1f} s', f'{speed["single_stream_reply_s"]:.1f} s',
        speed["replies"], speed["replies_empty"], speed["replies_cut_off"],
        f'{model["weights_gb"]:.1f} GB', escape(model["quant"]),
    )


def render():
    report = json.loads((HERE / "sample_results.json").read_text())
    systems = report["systems"]
    tiers = sorted({m["tier_gb"] for m in systems})
    buttons = "".join(
        f'<button value="{tier}" aria-pressed="{str(tier == 16).lower()}">{tier} GB</button>'
        for tier in tiers
    )
    controls = f'''<div class="memory" hidden><span id="ram-label">Maximum RAM</span>
        <div role="group" aria-labelledby="ram-label">{buttons}</div></div>'''
    rows = []
    for model in sorted(systems, key=lambda m: m["speed"]["in_run_reply_s_median"]):
        label = escape(model["label"])
        tier = model["tier_gb"]
        seconds = model["speed"]["in_run_reply_s_median"]
        score = model["scores_common"]["transcript"]["score"]
        rows.append(f'''<tr data-tier="{tier}" data-time="{seconds}" data-score="{score}">
            <th scope="row">{label}</th><td>{tier} GB</td><td>{seconds:.1f} s</td><td>{score:.2f}</td></tr>''')
    chart = Template((HERE / "comparison.html").read_text())
    heading = 'Score vs. time to answer <span>Fictional data</span>'
    summary = chart.substitute(chart_heading=f"<h3>{heading}</h3>", ram_controls=controls, rows="".join(rows))
    details = dict(
        shared=report["common_cases"], ram_controls=controls,
        comparison=chart.substitute(chart_heading="<h2>Score vs. time to answer</h2>", ram_controls="", rows="".join(rows)),
        scores=report_table("Scores by model", [
            "Score", "95% interval", "Plan", "Adjusted", "Criteria met", "Pass", "Any harm", "Serious harm", "Time",
        ], systems, score_cells),
        times=report_table("Time to answer by model", [
            "In run", "Alone", "Replies", "Empty", "Cut off", "Weights", "Quantization",
        ], systems, time_cells),
    )
    return summary, details
