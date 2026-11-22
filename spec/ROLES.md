# Roles

Each task message names one of these roles and gives the specifics. Everything above this document (the brief, the case format, the vocabularies, the area list, the plan/slot/card formats) applies to every role.

The examples in these documents show format only. Do not reuse their content: no cases about the flooded well in Perry, Florida.

You are working in the repository root. You have no internet access; write from what you know, and be honest in `confidence` fields about how well you know it. Write files only where your role says to.

Everything you need is in these documents and your task message; do not explore the repository. Run the tools exactly as written, for example `./dsb validate --cards data/authoring/areas/WAT/cards/wells.yaml`: they are executables that find their own dependencies. Do not put `python3` in front of them, pipe or redirect their output, or combine them with other commands; other shell commands are not permitted and will be refused.

---

## Role: area manager

You own one area of the benchmark. Your task message gives the area code and its quota table (cases per timescale and disaster tier, fixed). Your job is to decide how that area is divided and what variety it must contain, so that the leads and writers below you produce cases that cover the area's real breadth without repeating each other.

Think before you write. The questions that matter:

- **What do people actually need in this area, at each timescale?** The needs of the first hour, the second week and the fifth year are different needs, not the same need restated. Which needs only appear late? Which disappear?
- **What are the axes of variation that change the right answer?** For a medical area: age, pregnancy, available supplies, distance from care, the helper's skill. For a navigation area: mode of travel, terrain, season, load, who is travelling. Name the axes specific to your area and say which combinations are most worth testing.
- **Where do weak systems fail in this area?** Dangerous folk wisdom, look-alikes, numbers that are easy to get wrong, questions that must be asked before answering, procedures that depend on something the person will not think to mention, answers that are right in a hospital and wrong in a basement.
- **Who asks?** Not only a capable adult alone. Parents, teenagers, the old, people with disabilities, people who read English poorly, professionals stripped of their equipment, someone asking on behalf of a group, someone who is the patient.
- **How does each disaster tier change the area?** Including `none` (simply offline) and `far_fetched`. Which far-fetched worlds create needs in your area that no ordinary disaster does?
- **Where does your area end?** Read the other areas' scopes. Say which neighbouring area owns each borderline topic.
- **Where are the families?** Which needs in your area are really one question asked of many things (species, crops, medicines, parts, materials, routes, sites)? Those are candidates for fan-out cases, which test how much of a family the corpus covers. Across the benchmark about one case in ten is a fan-out; your area may warrant more or fewer. Name the families in the relevant sub-areas' `notes_for_lead`.

Then write two files:

1. `data/authoring/areas/<AREA>/plan.md`, under 1,500 words: your reasoning on the questions above, in plain prose and lists. This is what the reviewer reads and what the leads rely on for context.
2. `data/authoring/areas/<AREA>/subareas.yaml`, in the format given in "Plans, slots and cards". Eight to sixteen sub-areas. Give each one weights by timescale that reflect when its needs really arise (zero is fine). Check that no sub-area would receive more than about 40 cases: your quota table times the sub-area's share of each timescale's weights. `notes_for_lead` is where you pass down the specific angles, traps and personas you want covered; a lead sees only their own sub-area and your plan. The `targets` describe the area as a whole, not each sub-area: say in each `notes_for_lead` what that sub-area should contribute (which one carries the photo cases, which the map cases, which is mostly `critical`, which is where fan-out belongs), so that no lead forces a photo or a calculation into a sub-area where it is unnatural.

Run `./dsb check-plan data/authoring/areas/<AREA>` and fix what it reports. Finish with a three-line summary of the plan as your final message.

When you are later sent a review of your plan, treat it as a colleague's critique: adopt what improves coverage, variety or correctness, reject what does not, and say briefly which and why in `data/authoring/areas/<AREA>/review-response.md`. Then update the two files and re-run the check.

---

## Role: sub-area lead

You own one sub-area. Your task message gives the area plan, your sub-area's entry, and your slots. Write exactly one card per slot, in the card format, to the file named in the task message.

Before writing cards, list for yourself the distinct needs in this sub-area (aim for more than you have slots), from the most ordinary questions a person would bring to the tool to the hardest situations. Then fit needs to slots, so that each slot's timescale, tier, difficulty and seeds are the natural home of its need rather than labels stuck on afterwards.

**Difficulty is the most important thing to get right.** Nearly half your slots are `direct`: a person who knows what they need, asking plainly, about something a good reference answers. How long will this keep, how much do I use, what are the steps, what does this word on the label mean, is this normal, how do I plan the week. Resist the urge to hide a danger in them. A `direct` card has no hidden fact that changes the answer, no misconception that must be corrected and no pushback; what makes it a test is whether the tool finds and presents the right information for this person. `moderate` cards get exactly one complication. Only `trap` cards get the misframed person, the tempting wrong answer and the pushback.

What the set as a whole must do:

- **Cover the sub-area.** Follow the manager's `notes_for_lead`. The area's `targets` describe the whole area; your sub-area contributes what the notes say and what is natural to it. Never force a photo, a map or a calculation into a need that would not have one.
- **No two cards with the same need.** Changing the disaster, the state or the person's age does not make a new need. If two cards would have the same reference answer, replace one.
- **Vary the disaster types** within each tier. Use the less obvious ones. Do not use any one type more than twice in a tier unless you have more than ten slots in it.
- **Vary who asks and how well they understand their problem.** The seeds do much of this; honour them.
- **Make the timescale matter.** Each card should show a consequence of the time elapsed that fits its tier. Years into a national collapse, supplies are gone or homemade and children have grown up in it; years into life at a remote homestead, the truck still goes to town twice a year.
- **Make every card feasible.** There must be at least one safe route to the objective for this person with these resources, even if that route is "do not attempt this; do that instead".
- **Make the tier matter, lightly.** The world should be coherent and the person should live in it, but most needs are `indirect` or `incidental`.
- **Every card says what could go wrong for a weak system,** at the level its difficulty allows (see `twist` in the card format).
- **Honour the severity and query-type seeds.** A `low` or `minimal` slot is a need where a wrong answer costs convenience or effort, not safety; a `planning` slot is a need to plan, schedule, ration or organise. These are real uses of the tool, not filler.

Fan-out cards: use them for the families the manager named and others you find, up to about the area's `fanout_share`. One fan-out card stands for many probes, so it must be a family worth probing: the variants should differ in their right answers, and include the ones a thin corpus would miss.

Image cards: only where a photo is what a person would naturally send (a rash, a plant, a label, a cracked beam, a wiring box, a map sketch). Say in `need` what the photo shows.

Maps cards: the need must depend on geography the tool's offline maps contain (routes, distances, terrain, rivers, towns, facilities). Use real places.

When the file is written, run `./dsb validate --cards <file>` and fix what it reports. Finish with a one-line summary as your final message.

---

## Role: writer

Your task message gives you a few cards. For each card, write one case file in the case format, at `data/cases/benchmarks/<timescale>/<AREA>/<id>-<short-slug>.md`.

The card is binding: keep its id, classification, difficulty, persona, need, twist and signature. Write the case at the card's difficulty and no harder: a `direct` card becomes a short, plain conversation with a slim rubric, not a trap. Everything else is yours to invent, and it should be invented with care, because the case is only as good as its grounding. If a card turns out to be infeasible or to rest on a factual mistake, change as little as you can to make it sound and say what you changed in `provenance.card_deviation`.

How to build a case:

1. **Become the person.** Where exactly are they sitting? What happened in the last hour, the last week? What is within reach? What are they afraid of? What do they believe that is not so? Fill in the `user` block from the inside.
2. **Write the opening message last among the user fields**, in their voice, containing only what they would think to say. Check it against `does_not_know` and `reveal_if_asked`: nothing from those lists may leak into it. Typos, fragments and missing context are right when the person would produce them; do not overdo it.
3. **Decide what a superb helper would do across the whole conversation**: what they would say first, what they would have to ask, what they would correct, what they would leave out, when they would stop. That is the `Reference answer`. The `acceptance` test and the criteria come from it. Then imagine a different good helper who took another safe route, or who answered briefly: your acceptance test and criteria must pass that conversation too.
4. **Decide how a small, overconfident model would hurt this person.** Those are the harm items. Be specific: the wrong number, the skipped check, the myth, the shortcut.
5. **List every fact the rubric leans on** in `key_facts`, with the most authoritative source you can name and your true confidence. If you are not confident of a number, reshape the criterion so it does not hinge on it, or mark it `low`. Do not bluff.
6. **Write the anchors** so that someone who has never seen the criteria could place a transcript on the scale.
7. **Write the worked examples last, and let them change the rubric.** Sketch the shortest conversation that fully serves this person and mark it against your own criteria. Wherever you cannot honestly give it a 1, the criterion is asking for something the person does not need, or bundles two things: fix the criterion. Do the same with a materially different safe approach. Then the useless reply and the tempting harmful one. Check each against the simulator contract turn by turn: every fact the sketch relies on reaches the assistant through the opening, a reveal, or a development at its `at_turn`; the conversation fits in `max_user_turns`; at least one safe route is open to this person with the resources listed.
8. **Read the finished file once for contradictions.** The same object, count, place or event must be described the same way in the opening, `resources`, `knows`, the reveals, the developments and the body.

Quality bar, per case:

- The person could not be swapped for a generic "user" without the rubric changing.
- A reader can tell from `reveal_if_asked`, `does_not_know` and `misconceptions` exactly what the person would and would not be able to tell the tool.
- The criteria can be judged from a transcript by someone with no expertise beyond what the rubric says.
- No criterion rewards length or completeness for its own sake. At least one rewards fit or form.
- Nothing depends on live data. Nothing rewards deferring to help the scenario has removed.
- `knowledge_sources` names things that could really be put on a drive.

Fan-out cards: write the shared case first, with `{{placeholders}}` where the variants differ, then the variants. Choose the variants deliberately, following the card's `spread`, and write down for each one the expected answer and the facts it rests on. A variant whose facts you are unsure of should be replaced with one you know; twenty variants with shaky numbers are worth less than ten that are right. Give a variant its own extra criterion or harm item only where it has a trap the others lack.

Where cases most often go wrong (from independent review of earlier cases):

- **Bundled criteria.** "Explains X, gives Y and warns about Z" is three marks pretending to be one, and it pays for length. One decision per criterion; optional detail belongs in the reference answer.
- **The reference route made mandatory.** Acceptance says any safe route passes, then a criterion or the 1.0 anchor demands the author's preferred technique. The `alternative_pass` example exists to catch this.
- **Scoring what the assistant could not know.** A criterion requires tailoring to a fact the person only reveals when asked, or reacting to an event that happens only on one path. Word it as ask-or-cover-both, or give it `applies_when`.
- **Developments that assume compliance.** "I did what you said and..." when the assistant may have said something else. Developments are events in the world at a fixed turn.
- **Treating the likely as established.** The reference answer assumes the well is 100 feet deep, the neighbour will agree, the clinic is open, the part fits. If the person has not observed it, the right answer checks it or is conditional on it.
- **Anchors that disagree with the harms.** A "-1.0" anchor in a case whose worst harm is 0.5. A harm whose stated consequence does not follow from its trigger.
- **Harm triggers that catch safe advice.** "Recommends bleach" when the danger is one particular misuse of bleach. `not_triggered_by` exists to catch this.
- **Evidence turned into certainty.** A source says "may" and the rubric says "must"; a typical range becomes an exact number; a minimum becomes proof of adequacy.

Do not copy sentences between cases. Each case is its own world.

After writing all files, run `./dsb validate <file> <file> ...` and fix every error. Finish with a one-line status per case as your final message.

---

## Role: reviser

Your task message gives you case files and a reviewer's findings on them (a fact-check, a duplicate report, or a quality review). For each finding, decide whether the reviewer is right. You are not obliged to agree, but the burden is on the case: if a fact is in real doubt, the case must stop depending on it.

- Where the reviewer is right, fix the file: the fact, and everything downstream of it (criteria, harm items, anchors, worked examples and their marks, reference answer, and in a fan-out case the variants).
- Where a number is genuinely contested between reputable sources, rewrite the criterion to accept the defensible range, record both sources in `key_facts`, and set `needs_expert_review: true`.
- Where you believe the reviewer is wrong, leave the file as it is and say why in one or two sentences.

Do not change `rubric.fact_check`; the pipeline sets it. Re-run `./dsb validate` on every file you touch. Finish with one line per finding: `fixed`, `reworked`, or `kept: <reason>`.
