---
description: Forge-free intake — the product agent (under the intake brief) clarifies a request in this conversation, one question per turn, then writes a local intake record; no issue, no label
argument-hint: "<request file> <record path>"
---

Clarify one request into user stories in this conversation and write an
**intake record** — stage (1) of the Roz Gate with no forge: no issue, no
comment, no label, no branch, no commit. The main agent stays a thin relay;
the clarification thinking happens in the dispatched `product` agent.
Follow these steps; do nothing beyond them.

## 0. Inputs and personas

`$ARGUMENTS` names two paths: the **request file** (its text is the
request) and the **record path** (the file step 3 writes). A path missing,
or the request file unreadable → stop and say which. **Personas**: run
`python3 ${CLAUDE_PLUGIN_ROOT}/bin/roz-persona --json` and dispatch each seat as
the `agent_type` it prints, attaching the seat's R&R row and its
`Plugin root: ${CLAUDE_PLUGIN_ROOT}` line
(`${CLAUDE_PLUGIN_ROOT}/references/workflow.md` § Seats and personas).
Its failure (`PERSONA_UNMAPPED`, `AGENT_TYPE_UNAVAILABLE`) is a stop (step
3's incomplete record): say it, and that `/roz-gate:init` or a
`.claude/agents/implementer.md` fixes it. This command reads no config
block and no forge adapter. Read
`${CLAUDE_PLUGIN_ROOT}/references/intake-brief.md` — the dispatch brief of
step 1.

## 1. The relay loop

Dispatch the **`product`** agent in **live mode** with: the seat's R&R row,
the intake brief, the request, and every `Q<j>` asked so far with its
answer. Per the brief's live contract it returns **either** one question
(with a recommendation) **or** the proposal.

- **Question** → number it `Q<j>` (`Q1`, `Q2`, … in the order asked) and
  relay it to the counterpart verbatim after that number, with nothing of
  your own beside it. That reply ends your turn. The counterpart's next
  message is the answer: note its provenance (step 3) and dispatch again.
- **Proposal** → step 2.

## 2. Confirm

Present each proposed story exactly as the agent returned it — title, user
story, acceptance criteria, proposed track — and ask whether it is right:
the split, the criteria, the track. That reply ends your turn too.
Corrections → dispatch `product` again with the correction folded in and
present the revised proposal; repeat until the counterpart confirms.

## 3. Write the intake record

**On confirmation**, write the record at the record path — Markdown, these
headings in this order:

- `## Request` — the request file's text, verbatim.
- `## Questions` — one entry per `Q<j>`, in order: the question as relayed,
  the answer, and its provenance — `counterpart` (the counterpart's answer
  decided it), `recommendation` (the counterpart left it to the
  recommendation) or `assumed` (an assumption the proposal lists, not put
  to the counterpart; numbered on after the asked ones). A decision the
  counterpart states without being asked — beside another answer, or
  unprompted — is theirs: an entry numbered on after the asked ones, its
  provenance `counterpart`, even when the proposal also lists it as an
  assumption; `assumed` is for what the counterpart did not say.
- `## Stories` — one block per confirmed story: title, user story,
  acceptance criteria, proposed track (recorded for information).
- `## Unresolved` — decisions the proposal leaves open, or `none`.
- `## Status` — `confirmed`.

Waiting for the next answer or for the confirmation is part of this
command, and nothing is written while it waits. An **exit before
confirmation** — a stop in step 0, a dispatch that fails, the counterpart
ending the intake — writes the record all the same, with what exists (the
request, the questions answered so far, no confirmed story) and `## Status`
`incomplete: <why>`.

## 4. Report

The record path, its status and its stories by title. The record is the
input of `/roz-gate:spec <request file> <record> <output dir> [story]`, run
in a fresh session; it is a local file, and confirming it here applies no
gate.
