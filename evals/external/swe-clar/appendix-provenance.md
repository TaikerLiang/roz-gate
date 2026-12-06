# Appendix provenance (#464)

`appendix.txt` is arm R's only difference from arm U. It is appended to
SWE-Clar's `CLARIFICATION_SYSTEM` (two newlines between them) by
`driver.py`. `AUDIT_SYSTEM`, the client, supervisor and judge prompts are
unchanged in both arms.

- Source: Roz Gate 2.24.0, commit `ba8bd12` (main).
- Frozen before any held-out task was opened; sha256 and commit are in
  `freeze.json`.
- Scope: Roz Gate's clarification policy only. Not the plugin, its hooks,
  forge, gate labels or multi-agent loop.

## Line-by-line source

| appendix bullet | source at `ba8bd12` |
|---|---|
| ask only what only the Client can settle; read first | `references/intake-brief.md` § Rules while clarifying, "Explore before asking"; `agents/product.md`, `agents/em.md` ("If a question can be answered by exploring … read them instead of asking") |
| definition of a real decision | `references/intake-brief.md` § Track proposal, the decision-content test (second and third bullets) |
| single most important question per message | `references/intake-brief.md` § deliverable contract 1, **Live**; `commands/to-issues.md` § 2; `agents/product.md` ("Ask one sharp question at a time and wait for the answer") |
| either/or, recommendation and why, self-contained | `references/intake-brief.md` § deliverable contract 1, first paragraph |
| shape: label, one sentence, (a)/(b) bullets, marked recommendation, inline detail, one-line why | `references/next-stage-path-a.md` § A3, Open Questions requirement (item shape); `references/intake-brief.md` async batch format (bullets, marker, inline detail, must-read budget) |
| do not gold-plate; stop; never silently assume; unasked resolves to recommendation as assumption | `references/intake-brief.md` § Rules while clarifying, "Don't gold-plate the clarification"; § deliverable contract 2, **assumptions**; `agents/product.md` ("never wait and never silently assume") |
| disagreements: both sides, your pick, the Client decides | `references/intake-brief.md` § deliverable contract 2, **contested points**; § Multi-party rules ("You never resolve a disagreement") |
| confirmation message before finishing | `commands/to-issues.md` § 3 (confirm with the user; corrections are folded in and re-presented); `references/intake-brief.md` § deliverable contract 2 (acceptance criteria as observable checkboxes; assumptions) |

## Recorded edits

Forge- and loop-specific text was removed or rewritten. Nothing else was
added.

| original | appendix | why |
|---|---|---|
| "the human", "the gate holder", "the user" | "the Client" | SWE-Clar's counterpart |
| `← ✅ recommended` | `<- recommended` | ASCII; same marker |
| title `**[<role>] · Q<k> · <label>**` | "a 2-3-word label" | role tags and Q numbers exist for forge threads |
| "codebase, past specs, or existing issues" | "the job text, the existing code or the attachments" | what the candidate can read here |
| at most 6 visible lines per question; phone read | "Keep it short: question, options, one line of why" | the budget without the forge rendering rule |
| live proposal: title, user story, acceptance criteria, track | "the agreed behaviour as observable acceptance criteria, plus every assumption" | no issue, story template or track here |

## Left out (forge, loop or product mechanics)

Async batch mode (all questions at once, at most five, header, `1a 2b`
shorthand, `<details>` blocks), the summary trigger and footer, gate labels,
multi-party authority and attribution, the finalize dispatch, one issue = one
story, shrink-don't-grow (story scoping), track proposal, `(story-level)`
mirroring, spec-document rules (rule enumeration, provenance and evidence
tags, scenarios, glossary, port walk), inline review threads, the `**[`
comment marker, and the ID citation convention.
