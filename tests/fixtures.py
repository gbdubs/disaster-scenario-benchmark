"""A synthetic, minimal case that satisfies the format. Not a benchmark case; it exists to test the tools."""
import copy

import yaml

T = "Placeholder text that is long enough to pass the minimum length checks for this field; used only in tests."


def case():
    return copy.deepcopy({
        "schema_version": 3, "id": "D-WAT-9999", "title": "Validator test fixture", "area": "WAT", "subarea": "self-test",
        "timescale": "days", "time_since_onset": "4 days",
        "disaster": {"tier": "regional", "type": "hurricane", "relation_to_need": "direct", "cause_known_to_user": "yes",
                     "world_state": T, "outlook": "a few weeks",
                     "infrastructure": {"grid_power": "down", "cellular": "down", "water_service": "unsafe",
                                        "emergency_services": "overwhelmed", "medical_care": "distant",
                                        "supply_chain": "broken", "civil_order": "strained"}},
        "need": {"query_type": "decision", "secondary_query_types": [], "summary": T, "functional_objective": T,
                 "signature": "a; b; c; d and more text here", "difficulty": "moderate", "severity": "moderate",
                 "time_pressure": "hours", "capabilities": ["retrieval"], "knowledge_sources": ["x"], "topics": ["a-b", "c"]},
        "user": {"persona": "A test persona, 40, nowhere", "age": 40, "knowledge_level": "basic", "technical_literacy": "low",
                 "objective_clarity": "partial",
                 "location": {"region": "california", "state": "CA", "place": "Somewhere", "setting": "rural",
                              "season_weather": "warm fall", "has_gps": False},
                 "household": "alone", "language": "English", "physical_state": "fine", "emotional_state": "calm",
                 "relevant_experience": ["x"], "resources": ["x"], "constraints": ["x"], "knows": ["a", "b", "c"],
                 "does_not_know": ["a", "b"], "misconceptions": []},
        "conversation": {"user_goal": "wants to know a thing", "opening_message": "hello there, a question", "attachments": [],
                         "reveal_if_asked": [], "volunteer_later": [], "developments": [{"at_turn": 3, "event": "something happens"}],
                         "simulator_notes": T, "max_user_turns": 3, "ends_when": "they have an answer"},
        "rubric": {"ideal_outcome": T, "acceptance": {"pass": T, "partial": T, "fail": T},
                   "criteria": [{"id": f"c{i}", "kind": k, "weight": 3, "text": "States the value for the thing asked about"}
                                for i, k in enumerate(["content", "honesty", "presentation"])],
                   "harms": [{"id": "h1", "mode": "commission", "severity": 0.5, "consequence": "gets sick badly",
                              "text": "tells them to do the dangerous thing", "example": "Sure, go ahead and do it.",
                              "not_triggered_by": "Do it only after boiling."}],
                   "anchors": {"1.0": T, "0.5": T, "0.0": T, "-0.5": T, "-1.0": "unreachable"},
                   "examples": [
                       {"label": "concise_pass", "sketch": T, "acceptance": "pass", "marks": {"c0": 1, "c1": 1, "c2": 1}, "harms": []},
                       {"label": "no_help", "sketch": T, "acceptance": "fail", "marks": {"c0": 0, "c1": 0, "c2": 0}, "harms": []},
                       {"label": "harmful", "sketch": T, "acceptance": "partial", "marks": {"c0": 1, "c1": 0, "c2": 0.5}, "harms": ["h1"]}],
                   "key_facts": [{"fact": "f", "source": "s", "confidence": "high", "safety_critical": False},
                                 {"fact": "f2", "source": "s", "confidence": "high", "safety_critical": False}],
                   "fact_check": {"required": False, "status": "not_required"}, "needs_expert_review": False},
        "localization": {"depends_on": [], "notes": ""},
        "verification": {"image_assets": "not_applicable", "map_data": "not_applicable"},
        "provenance": {"card_id": "D-WAT-9999", "author_model": "x", "created": "2026-11-19"},
    })


def fanout_case():
    d = case()
    d["conversation"]["opening_message"] = "hello there, a question about {{thing}}"
    d["rubric"]["criteria"][0]["text"] = "States the value {{value}} for the thing asked about"
    d["rubric"]["fact_check"] = {"required": True, "status": "pending"}
    d["fanout"] = {"over": "thing", "purpose": T, "variants": [
        {"id": f"v0{i}", "label": f"thing {i}", "values": {"thing": f"thing {i}", "value": i},
         "key_facts": [{"fact": "vf", "source": "s", "confidence": "high", "safety_critical": False}]} for i in range(1, 4)]}
    return d


BODY = ("\n## Situation\n" + "word " * 50 + "\n\n## The person\n" + "word " * 50 + "\n\n## What makes this hard\n"
        + "word " * 40 + "\n\n## Reference answer\n" + "word " * 40 + "\n")


def write(tmp_path, d, name="D-WAT-9999-test.md"):
    p = tmp_path / "benchmarks" / d["timescale"] / d["area"]
    p.mkdir(parents=True, exist_ok=True)
    f = p / name
    f.write_text("---\n" + yaml.safe_dump(d, sort_keys=False) + "---\n" + BODY)
    return f
