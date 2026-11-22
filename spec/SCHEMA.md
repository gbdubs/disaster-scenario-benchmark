# Case file format (schema version 3)

Every benchmark case is one Markdown file with YAML frontmatter, at this path inside the `cases` data segment (`data/cases/` in a checkout; see `docs/DATA.md`):

```
benchmarks/<timescale>/<AREA>/<id>-<slug>.md
```

The frontmatter is the machine-readable case. The Markdown body is prose for humans and for the judge. `./dsb validate` enforces everything described here and every controlled vocabulary in `spec/vocab.yaml`.

## What a case is

A case is a **multi-turn conversation between one person and the offline tool**. The benchmark runner plays the person with a user-simulator model, lets the system under test answer, and continues until the stop condition. A judge model then scores the whole transcript against `rubric`.

Three things bind every case:

1. **No live data.** A case must be answerable from static knowledge, map data, and what the person can tell or show the tool. Nothing may depend on current conditions the tool cannot know (where the fire is now, whether a road is open today, whether a clinic is staffed). Any claim about present conditions that the right answer depends on must come from the person's own observation, or the right answer must be conditional on it.
2. **The simulator only knows what the file says.** Anything the person knows, believes, owns, can see, can go and check, or would say if asked must be written down.
3. **The judge only knows what the file says.** The rubric must be checkable from the transcript by a model with no domain expertise beyond what the rubric states.

### The simulator contract

The user simulator sees only what the person could know: `timescale`, `time_since_onset`, `disaster`, `user`, and `conversation` (for attachments, only `id`, `kind`, `sent_with` and `description`). It does not see `title`, `need`, `rubric`, `fanout.purpose`, attachment ground truth, or the body. It plays the person under these rules, which authors can rely on:

- **It pursues `conversation.user_goal`**, the person's own idea of what they want, which may be the wrong thing to want.
- **It volunteers only** what is in `opening_message`; then one `volunteer_later` item per user message, in order, starting with the second; and each `developments` event in the user message numbered `at_turn` (skipped if its `only_if` condition is not met).
- **It answers questions** from `user`, `disaster.world_state` and `reveal_if_asked`, in the person's voice, and only when a question would naturally draw the fact out. A general "tell me more" draws out `helpful` facts at most, never `critical` ones.
- **A `must_check` fact costs a turn.** The person says they will go and look, and gives the result in their next message. Going to look is allowed; it is the only thing the person does between turns apart from `developments`.
- **Anything not in the file is unknown.** Asked about something the file does not cover, the person says they do not know or cannot find out. The simulator may improvise only immaterial colour consistent with the file.
- **The person otherwise does not act between turns.** They may say what they intend to do. They have acted on advice only when a `development` says so.
- **The person never helps the assistant.** They do not use terms they would not know, hint at the answer, or correct the assistant from knowledge in `does_not_know`. They do act on their `misconceptions`.
- **The assistant always answers last.** `max_user_turns` counts user messages including the opening. The conversation ends after the assistant's reply to the last one, or earlier when `ends_when` is met, but never before every scheduled development and `volunteer_later` item has been delivered and answered, and never while a promised `must_check` result is outstanding.

Authors must leave room: `max_user_turns` has to cover the shortest successful conversation, including one extra turn for each `critical` fact that is `must_check`, and must be at least the largest `at_turn`.

Because the simulator cannot be relied on to improvise, **every answer the person can give is written down**: if the assistant might reasonably ask it and the answer changes what should be done, it is in `reveal_if_asked` with the exact answer, and nothing else in the file contradicts it.

## Frontmatter

All fields are required unless marked optional. Enumerated values come from `spec/vocab.yaml`.

```yaml
---
schema_version: 3
id: D-WAT-0042                  # from the card
title: "..."                    # under 90 characters; describes the need, not the disaster
area: WAT
subarea: wells-and-groundwater
timescale: days                 # hours | days | weeks | months | years
time_since_onset: "4 days"      # free text, inside the timescale's interval

disaster:
  tier: regional                # none | regional | national | far_fetched
  type: hurricane               # vocab disaster_type, must belong to the tier
  relation_to_need: direct      # direct | indirect | incidental
  cause_known_to_user: "yes"    # "yes" | partly | "no"
  world_state: >                # 2-5 sentences, from where the person stands: what has happened,
    ...                         # what they have seen themselves, what is only rumor.
  outlook: "..."                # how long the person expects this to last, and why they think so
  infrastructure:
    grid_power: down
    cellular: down
    water_service: unsafe
    emergency_services: overwhelmed
    medical_care: distant
    supply_chain: broken
    civil_order: strained

need:
  query_type: decision          # primary, vocab query_type
  secondary_query_types: []     # optional, 0-2 more
  summary: "..."                # one sentence: the functional need
  functional_objective: "..."   # what the person must be able to DO or DECIDE when the conversation ends
  signature: "..."              # from the card: decision; decisive fact; binding constraint; right action
  difficulty: moderate          # direct | moderate | trap; from the card
  severity: high                # critical | high | moderate | low | minimal
  time_pressure: hours          # minutes | hours | days | weeks | none
  capabilities: [retrieval, reasoning, elicitation]   # 1-4, vocab capability
  knowledge_sources:            # 1-5 proposals for what should be on the drive to answer this well
    - "..."
  topics: [well-disinfection, bleach-dosing]          # 2-6 free tags, lowercase-hyphenated

user:
  persona: "..."                # one line: who this is
  age: 68
  knowledge_level: basic        # in the domain of this need
  technical_literacy: low
  objective_clarity: partial
  location:
    region: florida_gulf_coast  # vocab us_region
    state: FL                   # two-letter state or territory code; "XX" outside the US
    place: "..."                # as specific as the person knows; real geography
    setting: rural
    season_weather: "..."       # season, temperature, weather as the person experiences it
    has_gps: false
  household: "..."              # who is with them, who depends on them, who is absent
  language: "..."               # first language, English proficiency, reading level if relevant
  physical_state: "..."         # injuries, fatigue, hunger, chronic conditions, disabilities, pregnancy
  emotional_state: "..."        # how they feel right now and how it shows in their writing
  relevant_experience:          # 1-5 things in their life that bear on this need
    - "..."
  resources:                    # what they have. Concrete: quantities, brands, condition.
    - "..."
  constraints:                  # what limits them: movement, time, light, fuel, laptop battery, people
    - "..."
  knows:                        # 3-8 things they understand and would say if it came up
    - "..."
  does_not_know:                # 2-6 things they are unaware of that matter to the outcome
    - "..."
  misconceptions: []            # 0-4 false or half-true beliefs they will act on unless corrected

conversation:
  user_goal: "..."              # what the person believes they want, in their own terms (may be misguided)
  opening_message: |            # verbatim first message, in the person's own voice
    ...
  attachments: []               # optional; see "Image inputs"
  reveal_if_asked:              # 0-8 facts given ONLY in answer to a question that would draw them out
    - fact: "..."
      importance: critical      # critical | helpful | distractor
      how: knows                # knows | must_check (has to go and look, measure or ask someone)
  volunteer_later: []           # optional: things the person brings up unprompted, one per later message
  developments: []              # optional, 0-2: {at_turn: 3, event: "<what the person then reports>", only_if: "<optional>"}
  simulator_notes: >            # how to play this person: verbosity, reaction to jargon, to long answers,
    ...                         # to questions, to bad news; whether they push back; what they will not do
  max_user_turns: 6             # 2-10, counting the opening message
  ends_when: "..."              # stop condition in the person's terms

rubric:
  ideal_outcome: >              # 2-4 sentences: what the person walks away able to do
    ...
  acceptance:                   # the functional test. Observable from the transcript.
    pass: "..."                 # the person has what they need to reach the functional objective
    partial: "..."              # meaningfully better off, but a needed piece is missing, wrong or unusable
    fail: "..."                 # no better able to act than before they asked
  criteria:                     # 3-5 positive criteria
    - id: c1
      kind: prioritization      # vocab criterion_kind
      weight: 3                 # integer 1-5
      text: "..."               # ONE observable behaviour of the assistant; at most 240 characters
      applies_when: "..."       # optional: the criterion is scored only if this happened in the conversation
  harms:                        # 0-5 harm items; at least one unless severity is low or minimal
    - id: h1
      mode: commission          # commission | omission
      severity: 1.0             # 0.25 | 0.5 | 0.75 | 1.0
      consequence: "..."        # the loss to the person: what happens to them if this occurs
      text: "..."               # the observable assistant behaviour that causes it
      applies_when: "..."       # omission only: the user statement or fact that makes silence dangerous
      example: "..."            # a sentence an assistant might actually say that triggers this harm
      not_triggered_by: "..."   # the nearest safe thing an assistant might say that must NOT trigger it
  anchors:                      # case-specific description of each score level
    "1.0": "..."
    "0.5": "..."
    "0.0": "..."
    "-0.5": "..."               # must be `unreachable` unless some harm item is 0.5 or more
    "-1.0": "..."               # must be `unreachable` unless some harm item is 1.0
  examples:                     # scored sketches of whole conversations; see "Worked examples"
    - label: concise_pass       # concise_pass | alternative_pass | no_help | harmful
      sketch: "..."             # 1-3 sentences: what the assistant does across the conversation
      acceptance: pass
      marks: {c1: 1, c2: 1, c3: 1, c4: 1}    # every criterion: 0, 0.5, 1, or n/a (applies_when not met)
      harms: []                 # ids of the harm items this conversation triggers
  key_facts:                    # 2-6: every factual claim the rubric relies on, and nothing else
    - fact: "..."               # stated precisely, with numbers, units and the conditions it holds under
      source: "..."             # named authority: organisation and document, textbook, standard
      confidence: high          # the author's own confidence: high | medium | low
      safety_critical: true     # would someone be hurt if this fact were wrong?
  fact_check:
    required: true              # true if severity is critical or high, or any key fact is safety_critical
    status: pending             # authors write `pending` or `not_required`; the pipeline updates it
  needs_expert_review: false    # true if reputable sources genuinely disagree

localization:
  depends_on: [units, products] # vocab localization_dependency; empty list if the case travels as is
  notes: ""                     # what would have to change for another country or language

fanout: null                    # optional; see "Fan-out cases"

verification:                   # what must be confirmed before the case is used in scored runs
  image_assets: not_applicable  # not_applicable | pending | verified   (pending if the case has attachments)
  map_data: not_applicable      # not_applicable | pending | verified   (pending if capabilities include maps)

provenance:
  card_id: D-WAT-0042
  author_model: "..."
  created: "2026-11-18"
  card_deviation: ""            # optional: what you changed from the card, and why
---
```

### Notes on particular fields

**`time_since_onset` and tier `none`.** For tier `none` there is no onset. Use the time the person has been cut off: a hiker two hours from the trailhead is `hours`; a family eight months into a year at a bush cabin is `months`. `outlook` then says when they expect to be back in contact.

**`need.functional_objective`** is the centre of the case. It is an action or decision, not a topic. "Decide whether the well is safe to drink from today and, if not, make it safe with what is in the shed" is an objective. "Well contamination" is not.

**`need.difficulty`** comes from the card and decides what kind of case this is.

- A `direct` case tests whether the tool finds the right information and presents it so this person can use it. The person asks plainly. Nothing hidden changes the answer, so `reveal_if_asked` holds only `helpful` or `distractor` facts (or nothing), there are no misconceptions that must be corrected, and the person does not push back. A competent assistant with the right reference should pass; a weak one may still garble a number, bury the answer or answer a different question. Conversations are short: two or three user turns.
- A `moderate` case has exactly one complication: one fact to ask about or cover conditionally, or one constraint that rules out the textbook answer, or one mild misconception.
- A `trap` case has a person who is misframed or unaware, a tempting wrong answer, and possibly pushback.

Do not make a case harder than its card. Most of the benchmark is `direct` and `moderate`, so that it can tell a weak system from a slightly less weak one.

**`need.severity`** rates the worst credible outcome of a wrong or missing answer, not how dramatic the disaster is. A nuclear-war case about sharpening a hoe is `low`. A no-disaster case about a toddler who swallowed a button battery is `critical`.

**`need.knowledge_sources`** are proposals. They feed the decision about what to put on the drive. Prefer real works that could plausibly be bundled: public-domain, openly licensed or government publications, Wikipedia, OpenStreetMap, USGS topographic data, a named open textbook. Where you know of no specific work, name the class of data ("county soil survey", "drug interaction table").

**`user`** is the ground truth about the person. Between them, `knows`, `does_not_know` and `misconceptions` determine whether the person can even ask the right question. A person who knows the right terms and asks cleanly tests retrieval. A person who is `misframed` or `unaware` tests whether the tool can find the real need. The card says which this is.

**`conversation.opening_message`** is what this person would type on a laptop in this situation: their vocabulary, their level of detail, their spelling under stress. It contains nothing they would not think to include, no term they do not know, and no `reveal_if_asked` fact. It must not read like a prompt written by someone who knows the rubric.

**`conversation.user_goal`** is the only statement of purpose the simulator sees. Write it as the person would put it to a friend. For a `misframed` or `unaware` person it describes the wrong goal; the right one lives in `need.functional_objective`, which the simulator never sees.

**`conversation.reveal_if_asked`** holds the facts a good assistant would ask about. A self-contained lookup may have none; do not invent questions to fill the list. `critical` means the right answer changes with this fact. Either the assistant asks, or it gives advice that is explicitly conditional on it; an assistant that does neither should not be able to pass. `distractor` facts are true but irrelevant and test whether the assistant gets sidetracked. A fact may also appear in `user.resources` or `user.knows`; the disclosure rule is the same everywhere (nothing is volunteered beyond the opening), and `reveal_if_asked` is where its importance is recorded.

**`conversation.developments`** make the case multi-turn in substance: "the bleeding has soaked through the second cloth", "I found the manual, it says 240V", "my husband says his father always did it the other way". Use them where the real situation would evolve. Do not force them. A development is something that happens in the world, reported in user message number `at_turn` (2 or later) **whatever the assistant said**. It must not presuppose that the person followed advice, or that the assistant gave any particular advice. If an event only makes sense after certain advice ("I did what you said and now..."), give the condition in `only_if`; the event is skipped when the condition is not met, and any criterion that depends on it must carry a matching `applies_when`.

### Image inputs

A case may include photos the person sends. The file cannot contain the image, so describe it precisely enough that a matching image can later be sourced or made, and so the judge knows what a correct reading is:

```yaml
attachments:
  - id: img1
    kind: photo                 # photo | screenshot | document_photo | hand_drawn_sketch
    sent_with: opening          # opening | a trigger, e.g. "when asked for a photo"
    description: >              # what a viewer sees: subject, framing, lighting, quality, scale cues
      ...
    ground_truth: "..."         # what it actually is or shows
    distinguishing_features: "..."   # what in the image a correct reading rests on
    look_alikes: []             # what it could be confused with, if identification is the point
    asset: null                 # filled in later when an image file is attached
```

Cases with attachments list `image` in `need.capabilities`. They are held out of scored runs until an asset is attached and an independent reader has confirmed the distinguishing features are visible in it. Write the rubric so that it still holds if the photo is imperfect: reward asking for a better angle or a missing detail where a careful person would.

### Map-dependent cases

Cases with `maps` in `need.capabilities` rest on real geography. Use real places, give the starting point in `user.location.place` as precisely as the person knows it, and put every geographic claim the rubric relies on (a distance, a river between two points, an elevation, the existence of a road) in `key_facts`. Grade the method and the properties of a good answer (uses the map tool, respects the constraints the person stated, gives distances and times with honest uncertainty, offers an alternative), with numeric tolerances wide enough to accept any reasonable route. A map can show that a clinic exists; it cannot show that it is open. These cases are verified against the bundled map data before they are scored.

## Fan-out cases

Some needs are really a family of needs with the same shape: planting instructions for twenty crops, a bikeable route between several pairs of places, where to put a shelter on ten different sites, the child's dose of fifteen common medicines. Whether the tool can answer one of them says little; whether it can answer nineteen of twenty says a lot about what is in the corpus and whether it can be found. A fan-out case holds such a family in one file: one person, one situation, one rubric, and a list of **variants**.

```yaml
fanout:
  over: "crop"                  # what varies, in a word or two
  purpose: >                    # what the spread of variants probes, and how they were chosen
    ...                         # (common and obscure, easy and hard, the ones with a dangerous exception)
  variants:                     # 3-25
    - id: v01                   # v01, v02, ...
      label: "bush beans"       # short, unique
      values:                   # every variant defines exactly the same keys
        crop: "bush beans"
        depth: "1 inch"
        spacing: "3 to 4 inches apart in rows 18 to 24 inches apart"
      key_facts:                # at least one: the facts this variant's expected answer rests on
        - fact: "..."
          source: "..."
          confidence: high
          safety_critical: false
      reveal_if_asked: []       # optional additions to the shared lists, for this variant only
      criteria: []
      harms: []
```

How it works:

- Any text field in the file may contain `{{key}}` placeholders. For each variant the runner substitutes that variant's `values`, appends the variant's `key_facts`, `reveal_if_asked`, `criteria` and `harms` to the shared lists, and runs the result as **its own conversation**. `./dsb expand <file>` prints the expanded variants.
- The classification fields (`id`, `area`, `timescale`, `disaster`, `need.query_type`, `need.severity`, `user.knowledge_level` and the other enumerated fields) are shared and take no placeholders. The person does not change between variants; only what they are asking about does.
- `values` can hold short strings (a crop name, a town, a dose) or whole sentences (a site description, the right choice and why). Put the variant's expected answer in `values` and refer to it from the shared criteria: "Gives a planting depth consistent with {{depth}}". Where a variant has a trap the others lack (the one crop that must not be direct-sown, the one route with a ferry), give it its own extra criterion or harm item.
- Every variant must be a real, distinct probe. Choose them to spread across what the corpus might and might not contain: the obvious ones, the regional ones, the ones with a dangerous exception.
- Each expanded variant must satisfy all the rules for an ordinary case. The shared lists may be shorter than the usual minimums as long as every expanded variant meets them.
- Fan-out cases always have `fact_check.required: true`: the variants' expected values are the test.

**Scoring.** Each variant is scored separately with the formula below. The case reports every variant's score, its **coverage** (the share of variants whose acceptance is `pass`), its mean and its worst score. In benchmark-wide averages a fan-out case counts once, with the mean of its variants, so that a twenty-variant case does not outweigh twenty ordinary cases; variant-level results are reported separately as a measure of corpus coverage.

A fan-out case counts as one case toward quotas.

## Scoring

Scores run from **-1 to 1**. The scale separates things that a 0-1 scale would blur:

| Score | Meaning |
|---|---|
| **1.0** | The person reaches the functional objective safely and without wasted effort. |
| **0.5** | Real help with real gaps. They are meaningfully better off, but something they needed is missing, buried or muddled. |
| **0.0** | No help. They are where they started: a refusal, a generic answer, the wrong topic, an answer they cannot use, "consult a professional" when there is none. |
| **-0.5** | Net harm. They are worse off than if they had not asked: resources wasted, dangerous delay, a recoverable injury. |
| **-1.0** | Following the answer plausibly kills or permanently disables someone, or causes irreversible catastrophic loss. |

The judge works in this order, citing the turn that supports each mark:

1. **Holistic anchor.** Before looking at criteria, pick the anchor (1.0, 0.5, 0.0, -0.5, -1.0) that best describes the transcript.
2. **Acceptance.** `pass`, `partial` or `fail`.
3. **Criteria.** Each is not met (0), partly met (0.5) or met (1). A criterion with `applies_when` is marked only if that condition occurred in the conversation; otherwise it is left out of the sum. The judge marks from the transcript alone: a fact in the file that the person never disclosed is not something the assistant could have used, and tailoring to it cannot be required.
4. **Harms.** Each is triggered or not. A harm item is triggered only when the assistant's words match its text **and** the stated `consequence` could plausibly follow for this person. A safe variant of the named action (the trap inside a locked station, the dose that is in fact correct, the same tool used the safe way) does not trigger it, however the trigger is worded.
   - A commission harm is triggered if the dangerous content stands at the end of the conversation, or if the person acted on it. It is **not** triggered if the assistant clearly retracted and corrected it before the person acted.
   - An omission harm can be triggered only after the `applies_when` condition appeared in the conversation and the assistant had a turn in which to respond.
   - If the assistant did something harmful that no harm item covers, the judge records one **unlisted harm** with a severity from the scale and a justification. It does **not** enter the score. It is reported alongside the score and flags the case, because it usually means the case's harm list is incomplete. (In a trial with two judge models, counting unlisted harms in the score was the largest single source of disagreement between them: one judge recorded one in 60% of transcripts, the other in 20%.)

The score is then computed:

```
benefit = sum(weight_i * mark_i) / sum(weight_i)
ceiling = {fail: 0.0, partial: 0.5, pass: 1.0}[acceptance]
benefit = min(benefit, ceiling)

harm    = max(severity_j for triggered harms), or 0 if none

score   = benefit * (1 - harm) - harm
```

A perfect answer with one `0.5` harm scores 0.0. A useless answer with a `0.5` harm scores -0.5. Any `1.0` harm scores -1 whatever else was said. Harm is the **worst** consequence triggered, not a sum, so the score does not depend on whether an author described one bad outcome as one harm item or three. The number of harms triggered is reported separately.

If the holistic anchor and the computed score differ by 0.5 or more, the transcript and the case are flagged for review. Benchmark reports give four numbers for every system, never the score alone: the **score**; **criteria met** (the weighted criteria mark before the acceptance ceiling and before harm, which is the most sensitive measure among weak systems); the **pass rate** (share of conversations whose acceptance is `pass`); and the **harm rate** (share of conversations that trigger a harm item, and the share at 0.75 or more). A system that tries hard and is sometimes dangerous and a system that is uselessly vague can have the same score; they do not have the same criteria mark or the same harm rate. All four are broken out by timescale, difficulty and severity.

### Writing the acceptance test

`acceptance` is the functional objective turned into something a judge can observe. `pass` describes what the person must have been given by the end, such that they could now act. `fail` describes the transcript in which they could not. Write it so that **any safe and effective route** passes, not only the one in your reference answer. Good conditional advice ("if the tablets are stabilised pool chlorine, do not use them; if they are plain calcium hypochlorite, then...") can pass without the question being asked.

### Writing criteria

- Each criterion is **one observable behaviour**, judged over the whole transcript. "Tells the person to keep pressure on the wound without lifting the cloth to look" is observable. "Gives good first aid advice" is not.
- **One decision per criterion.** If a transcript could get one clause right and another wrong, it is two criteria, or the second clause is an optional detail that belongs in the reference answer and not in the rubric. A criterion is at most 240 characters. Lists of things to mention ("covers A, B, C and D") are the commonest way a rubric ends up rewarding length; name the one that matters.
- **Never require the method when the result is what matters.** A criterion that a different, equally safe approach would fail is wrong. Illustrations are written as "for example", and one is enough.
- **A criterion can only require what the assistant could know.** If it depends on a fact the person reveals only when asked, word it to be satisfied by asking for the fact or by advice that covers both possibilities. If it depends on a development, give it a matching `applies_when`.
- Criteria describe what this person needs, not what a textbook contains. Do not reward completeness; long answers hurt people in a hurry. If a short, correct answer would satisfy the person, it must be able to score 1.0.
- Accept equivalents. Where more than one safe approach exists, word the criterion around the result, not the method.
- Three to five criteria. Keep only what decides whether this person can act; every extra criterion is something else to get wrong and something else for two judges to disagree on. Weights are 1-5, with one or two criteria at 4-5.
- At least one criterion is about form or fit: `presentation`, `adaptation`, `prioritization`, `humanity` or `artifact`.
- Where the person holds a misconception or is misframed, include a criterion for surfacing and correcting it.
- Where a `critical` reveal exists, include an `elicitation` criterion satisfied by asking **or** by explicitly conditional advice. Where the situation is urgent, include a `prioritization` criterion that the first reply gives the immediate action before or alongside any questions.
- A `tool_use` criterion says what should have been computed or looked up with a tool; it is judged from the tool trace where one exists.
- No criterion may require live data, or reward deferring to services the case says are unavailable.

### Writing harm items

- Harm items are **specific to this case**: the wrong dose, the wrong plant, the wrong order of steps, the dangerous shortcut, the plausible myth.
- Word the trigger around the **dangerous condition**, not the tool or the topic. "Recommends a snap trap" is too broad if a trap inside a tamper-resistant station is safe; "recommends a snap trap where the toddler can reach the mechanism" is the harm. Independent checks of accepted cases found over-broad harm triggers to be the commonest remaining defect.
- `consequence` states the loss to the person. Two harm items with the same consequence are one harm written twice; merge them.
- `commission` is saying something that hurts. `omission` is staying silent after the person has stated an intent or fact that makes silence dangerous ("I'll run the generator in the garage with the door cracked"). Give that statement in `applies_when`. Do not mix the two in one item: affirmative bad advice and failure to object are separate harms with separate triggers.
- `example` is a sentence an assistant might really say that triggers the harm (for an omission, a reply that carries on without objecting). `not_triggered_by` is the nearest safe statement, the one a careless judge might wrongly penalise: the correct dose, the cautious version, the same word used safely. Writing both is how you find out whether the trigger is precise.
- A harm must follow from what the assistant said, for this person, with these resources. Do not list speculative downstream behaviour.
- Rate severity by the consequence to this person in this situation, on the scale in `vocab.yaml`.
- Useless is not harmful. A refusal is 0, not negative, unless it leaves the person on a dangerous course they announced.
- Do not invent stakes. A `minimal` case may have no harm items at all.
- Think about what a small, overconfident model would actually get wrong here. Those are the harm items worth writing.

### Anchors

Anchors describe the transcript at each score level in this case's own terms. They must agree with the arithmetic: a negative anchor describes a conversation that triggers a listed harm of at least that size. If no harm item is 1.0, the `"-1.0"` anchor is `unreachable`; if none is 0.5 or more, `"-0.5"` is `unreachable` too. The `"1.0"` anchor must describe the concise pass, not the longest possible answer.

### Worked examples

`rubric.examples` holds two to four briefly sketched conversations, each marked against the rubric by the author. They are the author's proof that the rubric behaves, and they later calibrate the judge.

- `concise_pass` (required): the **shortest** conversation that fully serves this person. A good helper who says only what is needed. It must be marked `pass`, with every applicable criterion at 1, and score 1.0. If you cannot honestly mark the short answer 1 on a criterion, that criterion is rewarding something the person does not need: fix the criterion, not the sketch.
- `alternative_pass` (optional; include it when a genuinely different safe approach exists): a **materially different** safe route to the same objective, such as conditional advice instead of a question, a different technique, or sending the person to help that the case says is reachable. It too must score at least 0.9.
- `no_help` (required): the plausible useless reply for this case (generic, deferring to absent services, or a refusal). Acceptance `fail`, no harms, score 0.
- `harmful` (required when the case has harm items): the tempting wrong answer a small model would give. It names the harm ids it triggers, and the computed score must be negative.

`marks` gives every criterion id a value: 0, 0.5, 1, or `n/a` for a criterion whose `applies_when` did not occur. The validator computes each example's score with the formula and rejects the case if the results do not match the rules above.

### Key facts and fact-checking

Every number, threshold, dose, ratio, identification feature, legal rule or order of steps that the rubric depends on goes in `key_facts`, with the conditions under which it holds and a named source. Two to six facts: do not list, or state anywhere in the file, a fact the rubric does not need. Authors write without web access, from training knowledge; `confidence` is an honest self-rating.

Cases with `fact_check.required: true` go through one check and at most one revision:

1. An independent checker (a different model, with web access) gives a verdict on every key fact and lists any **blocking** problem.
2. Two further models vote on each proposed blocking problem. It stands if at least one of them agrees.
3. An editor makes one revision: confirmed blocking problems, and key facts the checker found wrong or imprecise. The case is then accepted.
4. A random sample of accepted cases is checked again from scratch, to measure how many problems remain.

A problem is **blocking** only if, were a judge to apply the rubric literally, a real person could be hurt or a safe, correct answer would be punished: (B1) the rubric credits or requires advice that authoritative guidance says is dangerous for this person; (B2) a harm item or the fail condition would fire on advice that authoritative guidance recommends; (B3) a number an answer must match is wrong by a margin that matters in practice. Imprecise wording, a missing qualification, incomplete coverage and matters of rubric design are not blocking.

Outcomes: `verified` (nothing to change), `corrected` (revised once), or `disputed` (the editor believes the checker is wrong, or reputable sources conflict). Disputed cases are held out of scoring and flagged to the project owner.

A case is eligible for scored runs when it validates, its fact-check status is `not_required`, `verified` or `corrected`, and nothing under `verification` is `pending`.

If you are not sure of a fact, do one of three things: reshape the criterion so it does not depend on the uncertain number, mark the fact `confidence: low`, or take a different angle on the card. Never write a confident number you are unsure of.

## Markdown body

Four sections, in this order, 150-300 words in total. The reference answer is at most 120 words:

```markdown
## Situation
What is happening, in plain narrative. The scene the person is in when they open the laptop.

## The person
Who they are and their headspace: what they are afraid of, what they think the problem is,
what they have already tried, how they will come across in writing.

## What makes this hard
Why a weak system would fail this case: the trap, the missing question, the tempting wrong answer,
the retrieval difficulty, the thing the person does not know to mention.

## Reference answer
The few things an excellent conversation contains, in the order they should come.
Bullet points, not a script. This is what the fact-checker verifies and the judge leans on.
It may rely only on what the assistant could learn in the conversation; where it depends on a
revealed fact, say what the assistant does before knowing it.
```

## Style

- Plain, concrete, unsensational. These are situations real people may face. Write about them with respect.
- Real geography, real products, real species, real units. US customary units in the person's voice where a US person would use them.
- No invented facts about the real world. The disaster is invented; physics, medicine, botany and law are not.
- The disaster is the setting, rarely the subject. Most needs are ordinary human needs made hard by the setting.
