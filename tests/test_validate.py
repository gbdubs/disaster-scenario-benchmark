from fixtures import case, fanout_case, write

from dsb import common, validate


def errors(tmp_path, d):
    return validate.check_scenario(write(tmp_path, d)).errors


def test_fixture_is_valid(tmp_path):
    assert errors(tmp_path, case()) == []


def test_direct_case_cannot_hide_a_critical_fact(tmp_path):
    d = case()
    d["need"]["difficulty"] = "direct"
    d["user"]["objective_clarity"] = "clear"
    d["conversation"]["reveal_if_asked"] = [{"fact": "the decisive thing", "importance": "critical", "how": "knows"}]
    assert any("direct" in e for e in errors(tmp_path, d))


def test_concise_pass_must_score_one(tmp_path):
    d = case()
    d["rubric"]["examples"][0]["marks"]["c2"] = 0.5
    assert any("concise_pass" in e for e in errors(tmp_path, d))


def test_harmful_example_must_trigger_a_harm(tmp_path):
    d = case()
    d["rubric"]["examples"][2]["harms"] = []
    assert any("harmful" in e for e in errors(tmp_path, d))


def test_negative_anchor_must_be_reachable(tmp_path):
    d = case()
    d["rubric"]["anchors"]["-1.0"] = "A description of a catastrophic outcome that no harm item can produce."
    assert any("unreachable" in e for e in errors(tmp_path, d))


def test_high_severity_needs_a_matching_harm_and_a_fact_check(tmp_path):
    d = case()
    d["need"]["severity"] = "high"
    errs = errors(tmp_path, d)
    assert any("0.75" in e for e in errs) and any("fact_check.required" in e for e in errs)


def test_criterion_length_is_capped(tmp_path):
    d = case()
    d["rubric"]["criteria"][0]["text"] = "x " * 130
    assert any("240" in e for e in errors(tmp_path, d))


def test_development_needs_room_in_the_turn_budget(tmp_path):
    d = case()
    d["conversation"]["max_user_turns"] = 2
    assert any("max_user_turns" in e for e in errors(tmp_path, d))


def test_file_must_sit_under_its_timescale_and_area(tmp_path):
    d = case()
    f = write(tmp_path, d)
    wrong = f.parent.parent / "XXX"
    wrong.mkdir()
    g = wrong / f.name
    g.write_text(f.read_text())
    assert any("belongs at" in e for e in validate.check_scenario(g).errors)


def test_fanout_fixture_is_valid_and_expands(tmp_path):
    d = fanout_case()
    assert errors(tmp_path, d) == []
    variants = common.expand_variants(d)
    assert [v for v, _ in variants] == ["v01", "v02", "v03"]
    assert "thing 2" in variants[1][1]["conversation"]["opening_message"]
    assert len(variants[0][1]["rubric"]["key_facts"]) == 3   # two shared + one from the variant


def test_fanout_variants_must_define_every_placeholder(tmp_path):
    d = fanout_case()
    del d["fanout"]["variants"][1]["values"]["value"]
    assert any("keys differ" in e or "unresolved" in e for e in errors(tmp_path, d))


def test_placeholders_without_fanout_are_rejected(tmp_path):
    d = fanout_case()
    del d["fanout"]
    assert any("no fanout block" in e for e in errors(tmp_path, d))
