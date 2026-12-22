---
description: Forge-free spec — the seats draft spec.md and technical-spec.md from a request and its intake record, their open questions are asked in this conversation one per turn, the owning seat folds each answer, and the files land in a local directory; no branch, no CR, no label
argument-hint: "<request file> <intake record> <output dir> [story]"
---

Write the stage-(2) spec of one story with no forge: the seats draft
`spec.md` and `technical-spec.md`, their open questions are asked here one
per turn, and the seat that raised each folds the answer into the spec.
Everything lands in the output directory: no branch, commit, CR, thread or
label. Follow these steps; do nothing beyond them.

## 0. Inputs and personas

`$ARGUMENTS`: the **request file**, the **intake record**
(`/roz-gate:intake`'s output), the **output dir**, and optionally the
**story** — its title or its position in the record's `## Stories`. The
request file, the record and the repository are the whole input; the
intake conversation is no input (the record is the interface). Stop and
say why when a path is missing or unreadable; when the record's
`## Status` is anything but `confirmed` (an `incomplete: <why>` record is
re-run through `/roz-gate:intake`, not specified); or when the record lists
several stories and no story argument picks one (name them). **Personas**:
run `python3 ${CLAUDE_PLUGIN_ROOT}/bin/roz-persona --json` and dispatch each seat as
the `agent_type` it prints, attaching the seat's R&R row and its
`Plugin root: ${CLAUDE_PLUGIN_ROOT}` line
(`${CLAUDE_PLUGIN_ROOT}/references/workflow.md` § Seats and personas).
Its failure (`PERSONA_UNMAPPED`, `AGENT_TYPE_UNAVAILABLE`) is a stop: say
it, and that `/roz-gate:init` or a `.claude/agents/implementer.md` fixes
it. This command reads no config block and no forge adapter. Read
`${CLAUDE_PLUGIN_ROOT}/references/spec-brief.md` — the rules of steps 2
and 3.

## 1. Bindings

The brief speaks of the forge loop. Here its terms bind as below — context
for its writing and folding rules; none of them is a forge operation, and
this command runs none:

- **the issue body** → the request, verbatim, plus the selected story's
  block of the record; **the issue's acceptance criteria** (`AC-<j>`) →
  that story's criteria, numbered in order;
- **the intake questions** (`Q<j>`) → the record's `## Questions`: an
  answer with provenance `counterpart` or `recommendation` is a ruling
  (`(from Q<j>)`), an `assumed` one is not (`(assumed)`);
- **the gate holder** → the conversation counterpart;
- **`<specs_dir>/<n>/`** → the output dir;
- **a thread** and **the user's answer** on it → the question asked in this
  conversation and the counterpart's next message;
- **the spec-gate kit's attention list** → `spec-status.md`'s
  `## Unresolved`; **the STOP exit** → step 5.

## 2. Draft

Per the brief's § Writing the spec: dispatch `em` and `product` →
`spec.md`, `implementer` → `technical-spec.md`, each with the bindings and
the output dir. Append the question batches they return to `spec.md`'s
`## Open Questions` — em/product first, implementer after — as `Q<k>`
numbered on after the record's last `Q<j>`; then its **Sweep first**
paragraph. Write `spec-status.md` in the output dir: `## Status`
`draft: review round not run`, `## Unresolved` listing every open `Q<k>`.

## 3. Review round

For each open `Q<k>` of the draft, in order:

1. Ask it here verbatim — the item as it stands in `## Open Questions`:
   title line, question, option bullets with the recommendation, italic
   why. One question; that reply ends your turn.
2. The counterpart's next message is the answer. Re-spawn the seat that
   raised it and fold per the brief's § Folding an answer: the decision
   lands in the rules, scenarios or `G<k>`/`C<k>` clauses it settles,
   tagged `(from Q<k>)`, and the item is marked resolved.
3. A question a fold raises is appended as a new `Q<k>` with the italic
   line *raised by the fold of Q<j>* and listed under `## Unresolved` —
   recorded, not asked. An answer the seat finds unfoldable leaves its item
   open and listed there too.

One pass over the draft's questions, then the round is complete; a draft
with no open question completes it at once.

## 4. Finish

Rewrite `spec-status.md`: `## Status` `reviewed` — the round completed,
whatever `## Unresolved` still lists — and `## Unresolved`: each open
`Q<k>` with its recommendation and every observability-walk limitation row
awaiting the counterpart's countersign, or `none`. Report the output dir,
the status and the unresolved list. `reviewed` means the local round
completed; it is no gate approval, and the report calls it reviewed — not
approved, signed or gate-passed.

## 5. Stop

What this command is unable to settle — a dispatch that fails, a seat that
reports the base lacks a dependency, the counterpart ending the round —
stops it: `spec-status.md` keeps `## Status` `draft: <why>` and the
unresolved list as it stands, and the report says what happened and the
recommended next step.
