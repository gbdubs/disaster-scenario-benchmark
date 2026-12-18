"""Run with 'uv run python examples/score.py'. These invented examples require no data access or models."""
import json
from pathlib import Path

from dsb import scoring


def examples():
    return json.loads(Path(__file__).with_name("walkthroughs.json").read_text())


def score(example):
    # The example combines each criterion's text, weight and illustrative judge mark for readability.
    rubric = {
        "criteria": [{"id": name, "weight": weight} for name, weight, _ in example["criteria"]],
        "harms": [{"id": "loss", "severity": example["harm"]}] if example["harm"] else [],
    }
    judgment = {
        "acceptance": example["acceptance"],
        "marks": {name: mark for name, _, mark in example["criteria"]},
        "harms": ["loss"] if example["harm"] else [],
    }
    return scoring.score_judgment(rubric, judgment)


if __name__ == "__main__":
    for example in examples():
        print(example["title"], score(example))
