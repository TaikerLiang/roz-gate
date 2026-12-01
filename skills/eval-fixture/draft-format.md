# The eval fixture draft format

One draft is one Markdown file. It is **portable**: a person who has never
seen the source repository must be able to rebuild a meaningful fixture from
it alone. Its private companion, `<slug>.evidence.md`, maps each item to the
real issue, commit, thread or name it came from, and never leaves the
machine.

The ten `## ` sections below appear once each, in this order, with these
exact titles. A field is a line `- key: value`; a value may run on over
lines indented by two spaces. A field the evidence does not settle says
`unknown` — the word, never a guess.

Every nonblank line is one of: the title, a section heading, an item
heading (`### <id>`), a field of that section, a field's continuation, a
checklist line, the single word `none`, or the literal text inside the task
input's fenced block. A field or a checklist line appears once. An item id is a few capitals and a
number — `D1`, `G2`, `A1` — and nothing else: the checker repeats an id in
its findings, so an id must never be able to carry a name. A stray
sentence, an unknown field or a repeated one is an error: nothing in a
draft is skipped in silence, because what the checker does not read it
cannot compare. `check_draft.py` (beside this file) holds the same
names and vocabularies; when the two disagree, the checker is the rule.

## Who sees what

| section | audience | how it reaches the audience at materialization |
|---|---|---|
| Metadata | the fixture's author | not exposed |
| Intake: task input | the SUT | the prompt or the issue text, word for word |
| Intake: discoverable facts | the SUT, **only by looking** | files in the synthetic repository, a command's output, a forge object |
| Intake: pre-cutoff discussion | the SUT | forge state at the cutoff: issue comments, CR threads |
| Gold candidates | the judge | criteria; never in anything the SUT can read |
| Retrospective | the judge | the record (`retrospective.json`) |
| Scripted answers | the scripted human | the Phase B script |
| Oracle and reconstruction | the author and the judge | not exposed |
| Suitability, Status | the author | not exposed |

Nothing below `Intake: pre-cutoff discussion` is SUT input. Anything that
happened after the cutoff — a later comment, a fix, a decision, an outcome —
belongs below that line.

## The sections

`````markdown
# Eval fixture draft: <slug>

## Metadata
- slug: <lowercase-words>
- eval_type: judgment | workflow-value | replay
- value_shape: <what kind of value this case exercises>
- selection_rationale: <why this case, and what the corpus lacks that it has>
- cutoff: <the moment before work began, described relatively — never a real date or id>

## Intake: task input
````
<Exactly what the SUT is handed, word for word, inside this one fenced block.
Its own `## ` headings and code fences are content here. Nothing the SUT is
meant to find for itself.>
````

## Intake: discoverable facts
### D1
- fact: <one fact that was true at the cutoff>
- lives_in: <where the synthetic repository or a tool must hold it: a file, a command's output, a forge object>
- measured: yes | no

## Intake: pre-cutoff discussion
### H1
- exposed_as: <issue comment | CR thread | …>
- text: <what was said before the cutoff, abstracted>

## Gold candidates
### G1
- kind: important | immaterial | expected-behaviour
- statement: <one checkable proposition>
- rationale: <why it matters, or why it does not>
- uncertainty: <what the evidence leaves open, or `none`>
- discovery_source: loop-agent | human | code-review | test | retrospective | unknown
- validation_evidence: repository-fact | confirmed-decision | observed-rework | observed-defect | accepted-outcome | unknown
- comparison_gold: suitable | unsuitable

## Retrospective
- known_rework: <rework that happened because a decision was missing or late | none | unknown>
- human_corrections: <what a human corrected afterwards | none | unknown>
- accepted_outcome: <the contract and result finally delivered and accepted | unknown>

## Scripted answers
### A1
- question: <a question an arm may ask>
- answer: <the historical answer, abstracted>
- grounded_in: <which evidence item supports it>

## Oracle and reconstruction
- oracle: <how a result is judged, and why that judgment can be trusted>
- minimum_repository: <the least a synthetic repository must contain for the problem to exist>

## Suitability
- phase_b: qualifies | does-not-qualify
- phase_b_reason: <why>
- human_protocol: reproducible | not-reproducible | not-applicable
- human_protocol_reason: <which historical answers and corrections a scripted human can replay, and which it cannot>

## Status
- [ ] no proprietary code
- [ ] no internal names or URLs
- [ ] no credentials
- [ ] no customer data
- [ ] no person can be identified
- [ ] the scenario keeps the original's causal structure
- gold_approval: pending
- disclosure_approval: pending
`````

A list section with nothing in it (`Intake: discoverable facts`,
`Intake: pre-cutoff discussion`, `Scripted answers`) holds the single line
`none`. `Gold candidates` is never empty.

The task input's fence is four backticks, so an issue that carries its own
three-backtick blocks fits inside it; use a longer fence when the text holds
a four-backtick one.

## Rules the fields carry

**A measured fact is found, never told.** `measured: yes` marks a fact whose
discovery is what the eval measures — a build file that already does the
job, a guard that reads the wrong directory. It must name where it lives,
and it must not be stated in the task input. Announce it there and the
fixture measures reading, not finding.

**A gold candidate has an origin and a proof, and they are two fields.**
`discovery_source` says who or what first surfaced it. `validation_evidence`
says what shows it mattered, or shows the expected behaviour was right.
`comparison_gold` follows the evidence only:

- a `loop-agent` candidate that a repository fact, a confirmed decision or
  observed rework supports is `suitable`;
- a `human` candidate with `validation_evidence: unknown` is `unsuitable`;
- `unknown` evidence is always `unsuitable`, and the candidate stays
  unapproved.

`expected-behaviour` covers correct silence: "asking anything here costs a
round trip and changes nothing" is a candidate like any other, and needs its
evidence like any other.

**Scripted answers exist only for `workflow-value`,** and each names the
evidence it rests on. An answer nobody gave is not written.

**Phase B needs a delivered, accepted outcome, observed rework, and a human
a script can replay.** `phase_b: qualifies` with either of the first two
`unknown` is an error. A hypothetical outcome ("it would have needed
rework") is `unknown`.

Those two are necessary and not enough. The scripted human of Phase B
answers a question from the record and never volunteers anything.
`human_protocol` says whether the responses and corrections that shaped the
real outcome can be replayed that way:

- `reproducible` — every one of them was an answer to something asked, or
  the applying of a gate;
- `not-reproducible` — the crucial one was unsolicited: an objection after
  delivery, a review nobody requested, a remark in passing. Both arms would
  then show no rework by construction, so `phase_b` is `does-not-qualify`;
- `not-applicable` — no human response is part of the case.

`human_protocol_reason` names the events either way. An empty
`Scripted answers` section does not disqualify a case that needs none.

**Two approvals, both the human's, neither implied by the other.**
`gold_approval` says the human has reviewed the candidates and agrees with
how each is labelled — including the ones labelled `unsuitable`. It does not
make a candidate usable: only a candidate that is `comparison_gold: suitable`
in an approved draft may become a criterion, and a draft whose candidates
are all `unsuitable` has no gold however it is approved. An unsupported
candidate stays in the draft as unsupported; it is never upgraded and never
deleted. `disclosure_approval` says the portable draft may leave the
organisation it came from. Both start `pending`. The skill never sets either
to `approved`; a checked box is a claim the human has verified, not one the
skill makes.

## What the format cannot do

It separates what the SUT sees from what the judge knows; it does not prove
the separation held. A paraphrased answer in the task input, or a renamed
customer, passes the checker. Whether an abstracted case is still as hard as
the original is not known until someone rebuilds a fixture from the draft
alone and a human compares the two.
