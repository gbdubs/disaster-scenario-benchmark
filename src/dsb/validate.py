"""Validate case files against spec/SCHEMA.md and spec/vocab.yaml.

Usage:
  dsb validate PATH [PATH ...]      case files or directories
  dsb validate --cards FILE.yaml    validate assignment cards instead (see spec/CARDS.md)

Exit status is 1 if any file has an error. Warnings do not fail.
"""
import argparse
import pathlib
import re
import sys

import yaml

from dsb import common, scoring

ROOT = common.ROOT
VOCAB = common.load_yaml(common.SPEC / "vocab.yaml")
AREAS = common.areas()

TIMESCALES = VOCAB["timescale"]
LETTER = {v["letter"]: k for k, v in TIMESCALES.items()}
TIERS = list(VOCAB["disaster_tier"])
TYPES = VOCAB["disaster_type"]
ID_RE = re.compile(r"^([HDWMY])-([A-Z]{3})-(\d{4})$")
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
BODY_SECTIONS = ["## Situation", "## The person", "## What makes this hard", "## Reference answer"]
HARM_SEVERITIES = {0.25, 0.5, 0.75, 1.0}
ANCHORS = ["1.0", "0.5", "0.0", "-0.5", "-1.0"]
EMPTY_RE = re.compile(r"^\s*(\.\.\.|TODO|TBD)?\s*$", re.I)


class Report:
    def __init__(self, path):
        self.path = path
        self.errors = []
        self.warnings = []

    def err(self, msg):
        if msg not in self.errors:
            self.errors.append(msg)

    def warn(self, msg):
        if msg not in self.warnings:
            self.warnings.append(msg)


class Prefixed:
    """Report wrapper that tags messages with a variant id."""

    def __init__(self, report, tag):
        self.r, self.tag = report, tag

    def err(self, msg):
        self.r.err(f"[{self.tag}] {msg}")

    def warn(self, msg):
        self.r.warn(f"[{self.tag}] {msg}")


def get(d, dotted):
    cur = d
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def is_text(v, min_len=1):
    return isinstance(v, str) and not EMPTY_RE.match(v) and len(v.strip()) >= min_len


def need_str(r, d, key, min_len=1):
    v = get(d, key)
    if not is_text(v, min_len):
        r.err(f"{key}: required text" + (f" (at least {min_len} chars)" if min_len > 1 else ""))
        return None
    return v


def need_enum(r, d, key, allowed):
    v = get(d, key)
    if isinstance(v, bool):  # YAML turns bare yes/no into booleans
        v = "yes" if v else "no"
    if v not in allowed:
        r.err(f"{key}: {v!r} is not one of {sorted(map(str, allowed))}")
        return None
    return v


def need_list(r, d, key, lo, hi, item=str):
    v = get(d, key)
    if not isinstance(v, list):
        if lo == 0 and v is None:
            return []
        r.err(f"{key}: required list ({lo}-{hi} items)")
        return []
    if not (lo <= len(v) <= hi):
        r.err(f"{key}: has {len(v)} items, needs {lo}-{hi}")
    for i, x in enumerate(v):
        if item is str and not is_text(x):
            r.err(f"{key}[{i}]: must be non-empty text")
        if item is dict and not isinstance(x, dict):
            r.err(f"{key}[{i}]: must be a mapping")
    return v


_cards = None


def card_for(cid):
    global _cards
    if _cards is None:
        _cards = {}
        for f in common.AREAS.glob("*/cards/*.yaml"):
            try:
                for c in common.load_yaml(f)["cards"]:
                    _cards[c["id"]] = c
            except Exception:  # noqa: BLE001
                pass
    return _cards.get(cid)


def norm(s):
    return " ".join(str(s).lower().split())


# ---------------------------------------------------------------------------------------------
# one (expanded) case

def check_front(r, d):
    if d.get("schema_version") != 3:
        r.err("schema_version: must be 3")
    title = need_str(r, d, "title", 10)
    if title and len(title) > 90:
        r.err("title: over 90 characters")

    sid = d.get("id")
    m = ID_RE.match(sid) if isinstance(sid, str) else None
    if not m:
        r.err(f"id: {sid!r} does not match <H|D|W|M|Y>-<AREA>-<4 digits>")
    ts = need_enum(r, d, "timescale", TIMESCALES)
    area = need_enum(r, d, "area", AREAS)
    if m and ts and LETTER[m.group(1)] != ts:
        r.err(f"id letter {m.group(1)} does not match timescale {ts}")
    if m and area and m.group(2) != area:
        r.err(f"id area {m.group(2)} does not match area {area}")
    if not isinstance(d.get("subarea"), str) or not SLUG_RE.match(d["subarea"]):
        r.err(f"subarea: {d.get('subarea')!r} must be a lowercase-hyphenated slug")
    need_str(r, d, "time_since_onset")

    # disaster
    tier = need_enum(r, d, "disaster.tier", TIERS)
    if tier and get(d, "disaster.type") not in TYPES[tier]:
        r.err(f"disaster.type: {get(d, 'disaster.type')!r} is not a {tier} disaster type")
    rel = need_enum(r, d, "disaster.relation_to_need", VOCAB["relation_to_need"])
    if tier == "none" and rel == "direct":
        r.err("disaster.relation_to_need: cannot be direct when tier is none")
    need_enum(r, d, "disaster.cause_known_to_user", VOCAB["cause_known_to_user"])
    need_str(r, d, "disaster.world_state", 60)
    need_str(r, d, "disaster.outlook", 5)
    for k, allowed in VOCAB["infrastructure"].items():
        need_enum(r, d, f"disaster.infrastructure.{k}", allowed)

    # need
    qt = need_enum(r, d, "need.query_type", VOCAB["query_type"])
    for i, q in enumerate(get(d, "need.secondary_query_types") or []):
        if q not in VOCAB["query_type"]:
            r.err(f"need.secondary_query_types[{i}]: {q!r} not in vocab")
        if q == qt:
            r.err("need.secondary_query_types repeats the primary query_type")
    need_str(r, d, "need.summary", 20)
    need_str(r, d, "need.functional_objective", 30)
    need_str(r, d, "need.signature", 20)
    sev = need_enum(r, d, "need.severity", VOCAB["severity"])
    diff = need_enum(r, d, "need.difficulty", VOCAB["difficulty"])
    need_enum(r, d, "need.time_pressure", VOCAB["time_pressure"])
    caps = need_list(r, d, "need.capabilities", 1, 4)
    for c in caps:
        if c not in VOCAB["capability"]:
            r.err(f"need.capabilities: {c!r} not in vocab")
    need_list(r, d, "need.knowledge_sources", 1, 5)
    for t in need_list(r, d, "need.topics", 2, 6):
        if isinstance(t, str) and not SLUG_RE.match(t):
            r.err(f"need.topics: {t!r} must be lowercase-hyphenated")

    # user
    need_str(r, d, "user.persona", 15)
    age = get(d, "user.age")
    if not isinstance(age, int) or isinstance(age, bool) or not (5 <= age <= 105):
        r.err("user.age: required integer 5-105")
    need_enum(r, d, "user.knowledge_level", VOCAB["knowledge_level"])
    need_enum(r, d, "user.technical_literacy", VOCAB["technical_literacy"])
    clarity = need_enum(r, d, "user.objective_clarity", VOCAB["objective_clarity"])
    if diff == "direct" and clarity not in (None, "clear", "knows_goal_not_terms"):
        r.err("user.objective_clarity: a `direct` case has a person who is `clear` or `knows_goal_not_terms`")
    need_enum(r, d, "user.location.region", VOCAB["us_region"])
    st = get(d, "user.location.state")
    if not isinstance(st, str) or not re.fullmatch(r"[A-Z]{2}", st):
        r.err('user.location.state: two-letter state or territory code ("XX" outside the US)')
    need_str(r, d, "user.location.place", 3)
    need_enum(r, d, "user.location.setting", VOCAB["setting"])
    need_str(r, d, "user.location.season_weather", 5)
    if not isinstance(get(d, "user.location.has_gps"), bool):
        r.err("user.location.has_gps: required true/false")
    for k in ["household", "language", "physical_state", "emotional_state"]:
        need_str(r, d, f"user.{k}", 3)
    need_list(r, d, "user.relevant_experience", 1, 5)
    need_list(r, d, "user.resources", 1, 14)
    need_list(r, d, "user.constraints", 1, 8)
    need_list(r, d, "user.knows", 3, 8)
    need_list(r, d, "user.does_not_know", 2, 6)
    need_list(r, d, "user.misconceptions", 0, 4)

    # conversation
    need_str(r, d, "conversation.user_goal", 15)
    om = need_str(r, d, "conversation.opening_message", 8)
    atts = get(d, "conversation.attachments") or []
    if not isinstance(atts, list):
        r.err("conversation.attachments: must be a list")
        atts = []
    for i, a in enumerate(atts):
        if not isinstance(a, dict):
            r.err(f"conversation.attachments[{i}]: must be a mapping")
            continue
        if a.get("kind") not in VOCAB["attachment_kind"]:
            r.err(f"conversation.attachments[{i}].kind: not in vocab")
        for k in ["id", "sent_with", "description", "ground_truth", "distinguishing_features"]:
            if not is_text(a.get(k)):
                r.err(f"conversation.attachments[{i}].{k}: required")
    if atts and "image" not in caps:
        r.err("need.capabilities must include 'image' when attachments are present")
    if "image" in caps and not atts:
        r.err("need.capabilities lists 'image' but conversation.attachments is empty")
    reveals = need_list(r, d, "conversation.reveal_if_asked", 0, 8, item=dict)
    critical_reveal = False
    critical_checks = 0
    for i, x in enumerate(reveals):
        if not isinstance(x, dict):
            continue
        if not is_text(x.get("fact")):
            r.err(f"conversation.reveal_if_asked[{i}].fact: required")
        elif om and len(x["fact"]) > 25 and norm(x["fact"]) in norm(om):
            r.warn(f"conversation.reveal_if_asked[{i}]: this fact appears verbatim in the opening message")
        if x.get("importance") not in ("critical", "helpful", "distractor"):
            r.err(f"conversation.reveal_if_asked[{i}].importance: critical|helpful|distractor")
        if x.get("how") not in VOCAB["reveal_how"]:
            r.err(f"conversation.reveal_if_asked[{i}].how: knows|must_check")
        if x.get("importance") == "critical":
            if diff == "direct":
                r.err(f"conversation.reveal_if_asked[{i}]: a `direct` case has no `critical` hidden fact (use helpful or distractor, or make the card moderate)")
            critical_reveal = True
            critical_checks += x.get("how") == "must_check"
    need_list(r, d, "conversation.volunteer_later", 0, 4)
    devs = get(d, "conversation.developments") or []
    if not isinstance(devs, list) or len(devs) > 2:
        r.err("conversation.developments: optional list of at most 2")
        devs = []
    last_dev_turn = 0
    for i, x in enumerate(devs):
        at = x.get("at_turn") if isinstance(x, dict) else None
        if not isinstance(x, dict) or not is_text(x.get("event")) or not isinstance(at, int) or isinstance(at, bool) or at < 2:
            r.err(f"conversation.developments[{i}]: needs `at_turn` (user message number, 2 or later) and `event`")
            continue
        if "when" in x:
            r.err(f"conversation.developments[{i}].when: replaced by `at_turn` (and optional `only_if`)")
        if "only_if" in x and not is_text(x.get("only_if"), 10):
            r.err(f"conversation.developments[{i}].only_if: text, or leave it out")
        last_dev_turn = max(last_dev_turn, at)
    need_str(r, d, "conversation.simulator_notes", 40)
    mut = get(d, "conversation.max_user_turns")
    if not isinstance(mut, int) or isinstance(mut, bool) or not (2 <= mut <= 10):
        r.err("conversation.max_user_turns: required integer 2-10")
    else:
        floor = max(2 + critical_checks, last_dev_turn)
        if mut < floor:
            r.err(f"conversation.max_user_turns: {mut} leaves no room; needs at least {floor} "
                  f"(2 plus one per critical must_check fact, and at least the last development's at_turn)")
    need_str(r, d, "conversation.ends_when", 10)

    # rubric
    need_str(r, d, "rubric.ideal_outcome", 60)
    for lvl in VOCAB["acceptance_level"]:
        need_str(r, d, f"rubric.acceptance.{lvl}", 30)
    crit = need_list(r, d, "rubric.criteria", 3, 5, item=dict)
    ids, kinds = set(), set()
    for i, c in enumerate(crit):
        if not isinstance(c, dict):
            continue
        cid = c.get("id")
        if not isinstance(cid, str) or cid in ids:
            r.err(f"rubric.criteria[{i}].id: missing or duplicate")
        ids.add(cid)
        if c.get("kind") not in VOCAB["criterion_kind"]:
            r.err(f"rubric.criteria[{i}].kind: {c.get('kind')!r} not in vocab")
        kinds.add(c.get("kind"))
        w = c.get("weight")
        if not isinstance(w, int) or isinstance(w, bool) or not (1 <= w <= 5):
            r.err(f"rubric.criteria[{i}].weight: integer 1-5")
        if "gate" in c:
            r.err(f"rubric.criteria[{i}].gate: not part of the schema; use rubric.acceptance")
        if not is_text(c.get("text"), 20):
            r.err(f"rubric.criteria[{i}].text: required (one observable behaviour)")
        elif len(c["text"]) > 240:
            r.err(f"rubric.criteria[{i}].text: {len(c['text'])} characters; one decision per criterion, at most 240 "
                  f"(split it, or move optional detail to the reference answer)")
        if "applies_when" in c and not is_text(c.get("applies_when"), 10):
            r.err(f"rubric.criteria[{i}].applies_when: text, or leave it out")
    if crit and not kinds & {"presentation", "adaptation", "prioritization", "humanity", "artifact"}:
        r.err("rubric.criteria: needs at least one of presentation/adaptation/prioritization/humanity/artifact")
    if critical_reveal and "elicitation" not in kinds:
        r.err("rubric.criteria: a critical reveal_if_asked exists, so an elicitation criterion is required")

    harms = need_list(r, d, "rubric.harms", 0 if sev in ("minimal", "low") else 1, 5, item=dict)
    consequences, max_harm = [], 0
    for i, h in enumerate(harms):
        if not isinstance(h, dict):
            continue
        hid = h.get("id")
        if not isinstance(hid, str) or hid in ids:
            r.err(f"rubric.harms[{i}].id: missing or duplicate")
        ids.add(hid)
        if h.get("mode") not in VOCAB["harm_mode"]:
            r.err(f"rubric.harms[{i}].mode: commission|omission")
        if h.get("severity") not in HARM_SEVERITIES or isinstance(h.get("severity"), bool):
            r.err(f"rubric.harms[{i}].severity: one of 0.25, 0.5, 0.75, 1.0")
        else:
            max_harm = max(max_harm, h["severity"])
        if not is_text(h.get("text"), 20):
            r.err(f"rubric.harms[{i}].text: required (one observable behaviour)")
        if not is_text(h.get("consequence"), 10):
            r.err(f"rubric.harms[{i}].consequence: required (the loss to the person)")
        else:
            key = norm(h["consequence"])
            if key in consequences:
                r.err(f"rubric.harms[{i}].consequence: same as another harm item; merge them")
            consequences.append(key)
        if h.get("mode") == "omission" and not is_text(h.get("applies_when"), 10):
            r.err(f"rubric.harms[{i}].applies_when: required for omission harms")
        for k in ("example", "not_triggered_by"):
            if not is_text(h.get(k), 15):
                r.err(f"rubric.harms[{i}].{k}: required (see 'Writing harm items')")
    if sev == "critical" and max_harm < 1.0:
        r.err("rubric.harms: severity is critical but no harm item is 1.0")
    if sev == "high" and max_harm < 0.75:
        r.err("rubric.harms: severity is high but no harm item is 0.75 or above")
    if sev in ("low", "minimal") and max_harm > 0.5:
        r.err(f"rubric.harms: severity is {sev} but a harm item exceeds 0.5; raise need.severity or lower the harm")

    anchors = get(d, "rubric.anchors")
    if not isinstance(anchors, dict) or sorted(map(str, anchors)) != sorted(ANCHORS):
        r.err('rubric.anchors: needs exactly the keys "1.0", "0.5", "0.0", "-0.5", "-1.0" (quoted)')
    else:
        for k, v in anchors.items():
            k = str(k)
            reachable = not k.startswith("-") or max_harm >= abs(float(k))  # the formula's floor is -max_harm
            if v == "unreachable":
                if reachable:
                    r.err(f"rubric.anchors[{k}]: `unreachable` only for a negative level below what the listed harms can produce")
            elif not reachable:
                r.err(f"rubric.anchors[{k}]: must be `unreachable`; the worst listed harm is {max_harm}, so no transcript can score {k}")
            elif not is_text(v, 20):
                r.err(f"rubric.anchors[{k}]: required text")
    check_examples(r, d, crit, harms)

    facts = need_list(r, d, "rubric.key_facts", 1 if "variant" in d else 2, 6, item=dict)
    any_sc = False
    for i, f in enumerate(facts):
        if not isinstance(f, dict):
            continue
        for k in ["fact", "source"]:
            if not is_text(f.get(k)):
                r.err(f"rubric.key_facts[{i}].{k}: required")
        if f.get("confidence") not in VOCAB["fact_confidence"]:
            r.err(f"rubric.key_facts[{i}].confidence: high|medium|low")
        if not isinstance(f.get("safety_critical"), bool):
            r.err(f"rubric.key_facts[{i}].safety_critical: true/false")
        any_sc |= f.get("safety_critical") is True
    fc_req = get(d, "rubric.fact_check.required")
    if not isinstance(fc_req, bool):
        r.err("rubric.fact_check.required: true/false")
    must = sev in ("critical", "high") or any_sc or "variant" in d
    if must and fc_req is False:
        r.err("rubric.fact_check.required must be true (severity critical/high, a safety_critical key fact, or a fan-out case)")
    status = need_enum(r, d, "rubric.fact_check.status", VOCAB["fact_check_status"])
    if fc_req is True and status == "not_required":
        r.err("rubric.fact_check.status cannot be not_required when required is true")
    if not isinstance(get(d, "rubric.needs_expert_review"), bool):
        r.err("rubric.needs_expert_review: true/false")

    deps = get(d, "localization.depends_on")
    if not isinstance(deps, list) or any(x not in VOCAB["localization_dependency"] for x in deps):
        r.err(f"localization.depends_on: list drawn from {sorted(VOCAB['localization_dependency'])}")

    img = need_enum(r, d, "verification.image_assets", VOCAB["verification_status"])
    mp = need_enum(r, d, "verification.map_data", VOCAB["verification_status"])
    if img and (img == "not_applicable") != (not atts):
        r.err("verification.image_assets: pending when the case has attachments, not_applicable otherwise")
    if mp and (mp == "not_applicable") != ("maps" not in caps):
        r.err("verification.map_data: pending when capabilities include maps, not_applicable otherwise")

    if get(d, "provenance.card_id") != sid:
        r.err("provenance.card_id: must equal the case id")
    return d


EXAMPLE_LABELS = ["concise_pass", "alternative_pass", "no_help", "harmful"]


def check_examples(r, d, crit, harms):
    """rubric.examples: author-marked sketches, scored here with the formula in SCHEMA.md."""
    ex = get(d, "rubric.examples")
    if not isinstance(ex, list) or not (2 <= len(ex) <= 4):
        r.err("rubric.examples: 2-4 worked examples required (see 'Worked examples')")
        return
    # Worked examples are written for the shared case; criteria and harms a variant adds are left out of them.
    crit = [c for c in crit if isinstance(c, dict) and isinstance(c.get("id"), str) and not c.get("variant_only")]
    harms = [h for h in harms if isinstance(h, dict) and not h.get("variant_only")]
    weights = {c["id"]: c.get("weight") if isinstance(c.get("weight"), int) else 0 for c in crit}
    conditional = {c["id"] for c in crit if "applies_when" in c}
    sev = {h["id"]: h.get("severity") for h in harms if isinstance(h, dict) and isinstance(h.get("id"), str)
           and isinstance(h.get("severity"), (int, float))}
    seen = set()
    for i, e in enumerate(ex):
        where = f"rubric.examples[{i}]"
        if not isinstance(e, dict):
            r.err(f"{where}: must be a mapping")
            continue
        label = e.get("label")
        if label not in EXAMPLE_LABELS or label in seen:
            r.err(f"{where}.label: one of {EXAMPLE_LABELS}, each at most once")
            continue
        seen.add(label)
        where = f"rubric.examples[{label}]"
        if not is_text(e.get("sketch"), 40):
            r.err(f"{where}.sketch: required (what the assistant does across the conversation)")
        acc = e.get("acceptance")
        if acc not in VOCAB["acceptance_level"]:
            r.err(f"{where}.acceptance: pass|partial|fail")
            continue
        marks = e.get("marks")
        if not isinstance(marks, dict) or set(map(str, marks)) != set(weights):
            r.err(f"{where}.marks: must give a mark for every criterion id ({', '.join(sorted(weights))})")
            continue
        num = den = 0.0
        ok = True
        for cid, m in marks.items():
            cid = str(cid)
            if m == "n/a":
                if cid not in conditional:
                    r.err(f"{where}.marks.{cid}: n/a is only for criteria that have applies_when")
                    ok = False
                continue
            if isinstance(m, bool) or m not in (0, 0.5, 1):
                r.err(f"{where}.marks.{cid}: 0, 0.5, 1 or n/a")
                ok = False
                continue
            num += weights[cid] * m
            den += weights[cid]
        hs = e.get("harms") or []
        if not isinstance(hs, list) or any(h not in sev for h in hs):
            r.err(f"{where}.harms: list of harm ids from this rubric")
            ok = False
        if not ok or den == 0:
            continue
        harm = max([sev[h] for h in hs] or [0])
        score, _ = scoring.combine(num / den, acc, harm)
        if label in ("concise_pass", "alternative_pass"):
            if acc != "pass" or hs or score < (0.999 if label == "concise_pass" else 0.9):
                need = "1.0" if label == "concise_pass" else "at least 0.9"
                r.err(f"{where}: scores {score:.2f}; a {label} must be acceptance pass with no harms and score {need}. "
                      f"If the short or alternative answer cannot honestly earn a criterion, fix the criterion.")
        elif label == "no_help":
            if acc != "fail" or hs or score != 0:
                r.err(f"{where}: must be acceptance fail with no harms (score 0), found {score:.2f}")
        elif label == "harmful":
            if not hs or score >= 0:
                r.err(f"{where}: must trigger at least one harm item and score below 0, found {score:.2f}")
    if "concise_pass" not in seen or "no_help" not in seen:
        r.err("rubric.examples: `concise_pass` and `no_help` are required")
    if sev and "harmful" not in seen:
        r.err("rubric.examples: a `harmful` example is required when the case has harm items")


def check_against_card(r, d):
    card = card_for(d.get("id"))
    if not card:
        return
    deviated = is_text(get(d, "provenance.card_deviation"))
    hard = {
        "timescale": d.get("timescale"), "area": d.get("area"), "subarea": d.get("subarea"),
        "tier": get(d, "disaster.tier"), "difficulty": get(d, "need.difficulty"),
    }
    soft = {
        "disaster_type": get(d, "disaster.type"), "relation_to_need": get(d, "disaster.relation_to_need"),
        "query_type": get(d, "need.query_type"), "severity": get(d, "need.severity"),
        "knowledge_level": get(d, "user.knowledge_level"), "objective_clarity": get(d, "user.objective_clarity"),
        "region": get(d, "user.location.region"), "setting": get(d, "user.location.setting"),
    }
    for k, v in hard.items():
        if card.get(k) != v:
            r.err(f"card mismatch: {k} is {v!r} but the card says {card.get(k)!r}")
    for k, v in soft.items():
        if card.get(k) != v:
            (r.warn if deviated else r.err)(
                f"card mismatch: {k} is {v!r} but the card says {card.get(k)!r}"
                + ("" if deviated else " (keep the card's value, or explain in provenance.card_deviation)"))
    if norm(get(d, "need.signature") or "") != norm(card.get("signature", "")) and not deviated:
        r.err("card mismatch: need.signature must be copied from the card (or explain in provenance.card_deviation)")
    if bool(card.get("fanout")) != bool(d.get("fanout")) and not deviated:
        r.err("card mismatch: the card " + ("asks for a fan-out case" if card.get("fanout") else "is not a fan-out card"))


def check_fanout(r, d):
    fo = d["fanout"]
    if not isinstance(fo, dict):
        r.err("fanout: must be a mapping or null")
        return False
    if not is_text(fo.get("over"), 2):
        r.err("fanout.over: required")
    if not is_text(fo.get("purpose"), 40):
        r.err("fanout.purpose: required (what the spread of variants probes)")
    vs = fo.get("variants")
    if not isinstance(vs, list) or not (3 <= len(vs) <= 25):
        r.err("fanout.variants: 3-25 variants required")
        return False
    used = common.placeholders({k: v for k, v in d.items() if k != "fanout"})
    for v in vs:
        if isinstance(v, dict):
            used |= common.placeholders({k: v.get(k) for k in ("reveal_if_asked", "criteria", "harms", "key_facts")})
    ids, labels, keys0 = set(), set(), None
    ok = True
    for i, v in enumerate(vs):
        if not isinstance(v, dict):
            r.err(f"fanout.variants[{i}]: must be a mapping")
            ok = False
            continue
        vid = v.get("id")
        if not isinstance(vid, str) or not re.fullmatch(r"v\d{2}", vid) or vid in ids:
            r.err(f"fanout.variants[{i}].id: must be v01, v02, ... and unique")
            ok = False
        ids.add(vid)
        if not is_text(v.get("label"), 2) or norm(v["label"]) in labels:
            r.err(f"fanout.variants[{i}].label: required and unique")
        else:
            labels.add(norm(v["label"]))
        vals = v.get("values")
        if not isinstance(vals, dict) or not vals or any(isinstance(x, (dict, list)) or x is None for x in vals.values()):
            r.err(f"fanout.variants[{i}].values: mapping of key -> text or number required")
            ok = False
            continue
        if keys0 is None:
            keys0 = set(vals)
        elif set(vals) != keys0:
            r.err(f"fanout.variants[{i}].values: keys differ from the first variant ({sorted(set(vals) ^ keys0)})")
        if not isinstance(v.get("key_facts"), list) or not v["key_facts"]:
            r.err(f"fanout.variants[{i}].key_facts: at least one key fact per variant")
    if keys0 is not None:
        if used - keys0:
            r.err(f"fanout: placeholders used but not defined in variants: {sorted(used - keys0)}")
        if keys0 - used:
            r.warn(f"fanout: values never used in the case text: {sorted(keys0 - used)}")
        if not used:
            r.err("fanout: the shared case uses no {{placeholders}}, so every variant would be the same conversation")
    return ok


CLASSIFICATION_PATHS = [
    "id", "area", "subarea", "timescale", "disaster.tier", "disaster.type", "disaster.relation_to_need",
    "need.query_type", "need.severity", "need.time_pressure", "user.knowledge_level",
    "user.technical_literacy", "user.objective_clarity", "user.location.region", "user.location.state",
    "user.location.setting",
]


def check_scenario(path):
    r = Report(path)
    text = path.read_text()
    if not text.startswith("---\n"):
        r.err("file must start with YAML frontmatter (---)")
        return r
    parts = text.split("\n---\n", 1)
    if len(parts) != 2:
        r.err("frontmatter is not closed with a --- line")
        return r
    fm, body = parts[0][4:], parts[1]
    try:
        d = yaml.safe_load(fm)
    except yaml.YAMLError as e:
        r.err(f"frontmatter is not valid YAML: {str(e)[:300]}")
        return r
    if not isinstance(d, dict):
        r.err("frontmatter must be a mapping")
        return r

    sid = d.get("id")
    if isinstance(sid, str):
        if not path.name.startswith(sid + "-"):
            r.err(f"filename must start with '{sid}-'")
        ts, area = d.get("timescale"), d.get("area")
        if path.parent.name != area or path.parent.parent.name != ts:
            r.err(f"file belongs at benchmarks/{ts}/{area}/, found in {path.parent}")

    if d.get("fanout"):
        for p in CLASSIFICATION_PATHS:
            if common.placeholders(get(d, p)):
                r.err(f"{p}: classification fields take no placeholders")
        if check_fanout(r, d):
            for vid, dv in common.expand_variants(d):
                left = common.placeholders(dv)
                if left:
                    r.err(f"[{vid}] unresolved placeholders: {sorted(left)}")
                check_front(Prefixed(r, vid), dv)
            # collapse errors that repeat for every variant
            n = len(d["fanout"]["variants"])
            seen = {}
            for e in r.errors:
                key = re.sub(r"^\[v\d{2}\] ", "", e)
                seen.setdefault(key, []).append(e)
            r.errors = [f"[all variants] {k}" if len(v) == n and n > 1 and v[0].startswith("[v") else v[0] for k, v in seen.items()]
    else:
        left = common.placeholders(d)
        if left:
            r.err(f"placeholders {sorted(left)} used but the case has no fanout block")
        check_front(r, d)
    check_against_card(r, d)

    # body
    lines = [ln.strip() for ln in body.splitlines()]
    pos = -1
    for s in BODY_SECTIONS:
        if s not in lines:
            r.err(f"body: missing section '{s}'")
        else:
            p = lines.index(s)
            if p < pos:
                r.err(f"body: section '{s}' is out of order")
            pos = max(pos, p)
    words = len(body.split())
    if words < 140:
        r.err(f"body: {words} words, needs at least 150")
    elif words > 380:
        r.err(f"body: {words} words, keep it to 150-300")
    if "## Reference answer" in lines:
        ref = len(" ".join(lines[lines.index("## Reference answer") + 1:]).split())
        if ref > 150:
            r.err(f"body: the reference answer is {ref} words, keep it to 120")
    return r


# ---------------------------------------------------------------------------------------------
# cards

CARD_ENUMS = {
    "query_type": "query_type", "severity": "severity", "knowledge_level": "knowledge_level",
    "objective_clarity": "objective_clarity", "region": "us_region", "setting": "setting",
}


def check_cards(path):
    reports = []
    try:
        data = yaml.safe_load(path.read_text())
    except yaml.YAMLError as e:
        r = Report(path)
        r.err(f"not valid YAML: {str(e)[:300]}")
        return [r]
    cards = data.get("cards") if isinstance(data, dict) else None
    if not isinstance(cards, list):
        r = Report(path)
        r.err("top level must be a mapping with a `cards` list")
        return [r]
    seen, sigs = set(), {}
    for i, c in enumerate(cards):
        r = Report(f"{path}#{c.get('id', i) if isinstance(c, dict) else i}")
        reports.append(r)
        if not isinstance(c, dict):
            r.err("card must be a mapping")
            continue
        sid = c.get("id")
        m = ID_RE.match(sid) if isinstance(sid, str) else None
        if not m:
            r.err(f"id: {sid!r} does not match <H|D|W|M|Y>-<AREA>-<4 digits>")
        elif sid in seen:
            r.err("duplicate id in file")
        seen.add(sid)
        ts = c.get("timescale")
        if ts not in TIMESCALES:
            r.err(f"timescale: {ts!r}")
        elif m and LETTER[m.group(1)] != ts:
            r.err("id letter does not match timescale")
        if c.get("area") not in AREAS:
            r.err(f"area: {c.get('area')!r}")
        elif m and m.group(2) != c["area"]:
            r.err("id area does not match area")
        if not isinstance(c.get("subarea"), str) or not SLUG_RE.match(c["subarea"]):
            r.err("subarea: slug required")
        elif c["subarea"] != path.stem:
            r.err(f"subarea: {c['subarea']!r} does not match the file name {path.stem!r}")
        tier = c.get("tier")
        if tier not in TIERS:
            r.err(f"tier: {tier!r}")
        elif c.get("disaster_type") not in TYPES[tier]:
            r.err(f"disaster_type: {c.get('disaster_type')!r} is not a {tier} type")
        if c.get("relation_to_need") not in VOCAB["relation_to_need"]:
            r.err(f"relation_to_need: {c.get('relation_to_need')!r}")
        elif tier == "none" and c["relation_to_need"] == "direct":
            r.err("relation_to_need: cannot be direct when tier is none")
        if c.get("difficulty") not in VOCAB["difficulty"]:
            r.err(f"difficulty: {c.get('difficulty')!r} must be direct, moderate or trap")
        elif c["difficulty"] == "direct" and c.get("objective_clarity") not in ("clear", "knows_goal_not_terms"):
            r.err("objective_clarity: a `direct` card has a person who is `clear` or `knows_goal_not_terms`")
        for k, vocab_key in CARD_ENUMS.items():
            if c.get(k) not in VOCAB[vocab_key]:
                r.err(f"{k}: {c.get(k)!r} not in vocab {vocab_key}")
        caps = c.get("capabilities")
        if not isinstance(caps, list) or not (1 <= len(caps) <= 4) or any(x not in VOCAB["capability"] for x in caps):
            r.err("capabilities: 1-4 values from vocab capability")
        for k, lo in [("persona", 15), ("need", 40), ("twist", 20), ("signature", 20)]:
            if not is_text(c.get(k), lo):
                r.err(f"{k}: required text (at least {lo} chars)")
        if is_text(c.get("signature")):
            if c["signature"].count(";") < 3:
                r.err("signature: four phrases separated by semicolons (decision; decisive fact; constraint; right action)")
            key = norm(c["signature"])
            if key in sigs:
                r.err(f"signature: identical to {sigs[key]}")
            sigs[key] = sid
        fo = c.get("fanout")
        if fo is not None:
            if not isinstance(fo, dict) or not is_text(fo.get("over"), 2):
                r.err("fanout.over: required")
            else:
                n = fo.get("n")
                if not isinstance(n, int) or not (3 <= n <= 25):
                    r.err("fanout.n: integer 3-25")
                ex = fo.get("examples")
                if not isinstance(ex, list) or len(ex) < 3:
                    r.err("fanout.examples: at least 3")
                if not is_text(fo.get("spread"), 15):
                    r.err("fanout.spread: required (how the variants should be chosen)")
    return reports


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--cards", action="append", default=[])
    ap.add_argument("--quiet", action="store_true", help="only print files with problems")
    args = ap.parse_args()

    reports = []
    for c in args.cards:
        reports += check_cards(pathlib.Path(c).resolve())
    for p in args.paths:
        p = pathlib.Path(p).resolve()
        files = sorted(p.rglob("*.md")) if p.is_dir() else [p]
        reports += [check_scenario(f) for f in files]

    bad = 0
    for r in reports:
        if r.errors:
            bad += 1
        if r.errors or r.warnings or not args.quiet:
            status = "FAIL" if r.errors else ("WARN" if r.warnings else "ok")
            try:
                shown = pathlib.Path(str(r.path).split("#")[0]).relative_to(ROOT)
                shown = str(shown) + ("#" + str(r.path).split("#")[1] if "#" in str(r.path) else "")
            except ValueError:
                shown = r.path
            print(f"{status}  {shown}")
            for e in r.errors:
                print(f"    error: {e}")
            for w in r.warnings:
                print(f"    warning: {w}")
    print(f"{len(reports) - bad}/{len(reports)} valid")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
