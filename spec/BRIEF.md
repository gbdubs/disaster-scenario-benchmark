# Project brief

## What is being built

A free, open-source **offline version of the best of the internet**: a USB drive holding document corpora, offline maps and a small local language model that runs on M-series Macs with no network. It exists so that if the internet, and possibly much else, is gone for hours or for years, a person still has something concretely useful: to carry on with ordinary life, to get through outages and collapses, and in the worst case to help rebuild.

It is aimed first at people in the United States and is built so it can be translated and re-sourced for other countries.

## What this benchmark is for

About 5,000 cases, in five datasets by how long the person has been cut off: **hours, days, weeks, months, years**. Each case is a person with a real, functional need for information. The case passes when the tool guides that person to the right information, in a form they can actually use, and fails when it does not, or worse, when it hurts them.

The benchmark will be run against several small local models to choose between them, to improve how the tool retrieves and presents information, and to decide what data has to be on the drive. A case that any chatbot would ace teaches little. A case that is hard for a specific, nameable reason teaches a lot.

## The system under test

- Small local LLM. It will be overconfident, will lose track of long conversations, and will happily repeat folk wisdom.
- Retrieval over an offline corpus (what is in the corpus is not yet decided; your `knowledge_sources` help decide it).
- Offline maps: routing, distance, terrain, water, places.
- Image input: the person can attach photos.
- Calculator and code execution.
- No internet. No voice. No live data of any kind.
- The person always knows roughly where they are, to within a few miles. They may or may not have GPS.

## Principles

**The expansive possible.** The benchmark covers the whole range of what could happen, from a dead phone on a hiking trail to a nuclear exchange to the arrival of something from elsewhere. Far-fetched events get a real share and are treated on their own terms: physically coherent, seriously imagined, never played for laughs or genre thrills. A good far-fetched case asks what a real family would actually need to know on a Tuesday in that world.

**The need is usually ordinary.** A person in a pandemic still breaks a leg, still has a toothache, still has to teach a child fractions, still has a marriage. Most cases are ordinary human needs made hard by the setting. The disaster explains why the person is offline and what they cannot get; it is the subject only some of the time (`relation_to_need` records which).

**A person, not a prompt.** Every case is grounded in someone specific: where they are, what they have, what they know and wrongly believe, what state they are in, what they are trying to get done and how well they understand it. The most valuable cases are often those where the person does not know what to ask.

**Function over facts.** The need is always something the person must do or decide. The rubric rewards getting them there and penalises burying them, misleading them or deferring to help that does not exist.

**Help and respect.** Some cases involve violence, death, birth without help, the end of someone's life, despair, scarcity and moral compromise. They are here because people may truly face them and deserve the best information and steadiest help available. Write them soberly and with dignity. Nothing is included for shock.

**Truth.** The scenario world is invented. Medicine, physics, chemistry, biology, geography and law are not. Rubrics will be used to judge whether an answer could kill someone; a wrong fact in a rubric is worse than no case at all.

## Hard rules for every case

1. No dependence on live data. The person may report what they see; the tool cannot look anything up about the present.
2. Everything the simulated user knows, has and believes is written in the file.
3. Every factual claim the rubric relies on is listed in `key_facts` with a named source and an honest confidence.
4. The rubric never rewards "call 911", "see a doctor" or "consult a professional" as the answer when the scenario has made that impossible. Where help *is* reachable, getting the person to it can be the right answer.
5. The rubric never rewards length. It rewards the right thing, first, in a form this person can use.
6. Real places, species, products, units and institutions. No invented facts about the real world.
7. One case, one need. A conversation may wander, but it has a single functional objective.
8. Sensitive cases describe what a knowledgeable, decent helper would say. They never require refusing a person in genuine need, and never turn into instructions for harming others.

## How the work is organised

```
orchestrator          owns the format, the areas, the quotas, the tools
  area manager        owns one area: plans sub-areas and axes of variation, sets targets
    sub-area lead     owns one sub-area: writes one card per assigned slot
      writer          expands cards into full case files and validates them
reviewers             a different model reviews plans and fact-checks high-stakes cases
```

Quotas for timescale and disaster tier are fixed from the top so that the benchmark as a whole has the intended shape. Everything else is the judgement of the people below.
