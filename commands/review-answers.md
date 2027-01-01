---
description: Host one turn of the stage-(7) review conversation — answer the user's CR comments from the artifacts, dispatch a seat when judgment is needed, and act only on what they confirm
argument-hint: "[issue-number]"
---

Host **one turn** of the user's review at stage (7) (see
`${CLAUDE_PLUGIN_ROOT}/references/workflow.md` → (7) Review). The user is
reading the CR and talking; you answer, and you act only on what they
confirm. Follow these steps; do nothing beyond them.

## 0. Load config & forge adapter

Read the `### Roz Gate config` block in the project's CLAUDE.md (or CLAUDE.local.md) (`forge`,
`test`, `acceptance_test`, `env_sync`, `specs_dir`, `acceptance_dir`,
`fix_rounds`). `fix_rounds` is optional — a non-negative integer, the fix-and-rerun
budget; **absent → 3; any other value → stop here, before the lock**, a
config error like a missing block: name the key and the value, default
nothing. **Local keys** — `default_branch`, `inbox_label`, `inbox_assignee`,
`helper_model`, `branch_user`, `branch_template` are per person,
per clone, never in the block: run `python3 ${CLAUDE_PLUGIN_ROOT}/bin/roz-config --json`
and use its values (`.claude/roz-gate.local.json`, defaults resolved — the
remote's HEAD branch, empty lists, empty strings). **Branch names**: bind `<spec-branch>`,
`<feat-branch>`, `<qa-branch>`, `<fast-branch>` per
`${CLAUDE_PLUGIN_ROOT}/references/branch-names.md` (the local key
`branch_template`, `""` → `{kind}/{n}`; an existing branch is found by
Lookup, never guessed). Nothing below spells a branch name. Then
`${CLAUDE_PLUGIN_ROOT}/references/forge-<forge>.md` for the concrete CLI behind
every CAPITALIZED-OP. Missing config → stop; tell the user to run
`/roz-gate:init`. **Personas**: run
`python3 ${CLAUDE_PLUGIN_ROOT}/bin/roz-persona --json` and dispatch each seat as
the `agent_type` it prints, attaching the seat's R&R row and its
`Plugin root: ${CLAUDE_PLUGIN_ROOT}` line
(`${CLAUDE_PLUGIN_ROOT}/references/workflow.md` § Seats and personas).

## 1. Find the conversation (read-only)
- Issue `<n>` from `$ARGUMENTS`, or every issue labelled
  `status: in-user-review`. Skip any carrying `status: processing` (another
  command holds it).
- The CR is `<spec-branch>` for `track: spec`, `<fast-branch>` for `track: fast` (CR-FIND).
  Missing or closed while the label persists → report it and act on nothing.
- **Read all three channels** — THREADS-LIST (inline threads), REVIEWS-LIST
  (review summary bodies), CR-COMMENTS-LIST (top-level comments). An item is
  **unheard** when its latest entry does **not** start with `**[` or `✅ [`.
  A thread is one item; a top-level comment or a review body is one item
  together with every marker comment that cites its URL (step 3, rule 3),
  and its latest entry is the latest of those (#556).
  The gate-kit comment is the loop's own, never an item (it opens with the
  kit's blind-spot header, not a `**[` marker).
  **Ignored logins** (#547) — the config block's `review_ignore_logins`
  (optional, comma-separated logins; absent or empty → nothing is ignored).
  An entry is **ignored** when its author is on the list — logins compared
  case-insensitively, `app/` prefix and `[bot]` suffix stripped — and it
  does not open with `**[` or `✅ [` (a marker entry is the loop's own,
  whoever posts it). Apply the test above with ignored entries left out:
  the latest entry is the latest one not ignored, so a person's comment
  followed by an ignored one is still unheard, and an item with no other
  entry is not an item. An ignored entry is never answered, in step 3 or
  after it.
  Nothing unheard → report "nothing new" and stop; no lock was taken.

## 2. Lock
LABEL-ADD `status: processing`. It coexists with `in-user-review` — a mutex,
not a phase. Every exit removes it.

## 3. Answer — one item at a time, oldest first

**You are the bridge, not a seat.** Every sentence you write is one of:
- a **verbatim quote** from a named artifact with a permalink **at a SHA**
  (spec line, decision-ledger entry, prior ruling, code) — a branch link
  rots when the line moves;
- the **verbatim return of a dispatched seat**;
- a **fact about repo or forge state** ("merged at `abc1234`", "the suite is
  green").

Anything you add beyond those is marked `interpretation:` — marking makes it
visible, it does not license it. A sentence that claims something about the
product, the design, or correctness and is none of the three above is **new
judgment: dispatch the seat that owns it** (`${CLAUDE_PLUGIN_ROOT}/references/workflow.md`
R&R). A behavioural claim cites a spec rule or a test, never a code line alone.

**Every write obeys three rules** — they are one mechanism with the detection
predicate in step 1, and breaking any of them makes the conversation answer
itself on the next patrol pass:
1. It starts literally with `**[review] · answer**`, `· question`, or
   `· addressed`. An item you can answer gets `· answer` first; a decision
   ask is a separate `· question`. **Never open with a quote block**
   (guard-gate denies a quote-opening, marker-carrying comment mechanically).
2. **Only you post to the CR.** A dispatched seat returns text; you post it,
   prefixed. (The intake relay rule, unchanged.)
3. It cites the URL of the comment it answers, and it never resolves the
   thread — at (7) the user asked, so the user's satisfaction closes it.

Many items end here: a question answered from the ledger costs no dispatch and
changes nothing. That is the common case, not a shortcut.

## 4. Before proposing any change — one seat opinion
**Any resolution that would edit a file gets one seat opinion first**, before
you read anything back. The trigger is the act you are about to take, not your
reading of what the user meant:

| About to edit | Seat |
|---|---|
| `<specs_dir>/<n>/spec.md`, or any user-visible behaviour | `product` |
| `technical-spec.md` or implementation code | `implementer` |
| nothing — pure explanation | **none** |

The seat's (7) deliverable is narrow: enumerate happy/edge/failure for the
proposed change, and **name which existing rules or scenarios it invalidates**.
Its answer goes into the readback — it is the only thing at (7) that puts a
failure branch in front of the user.

`track: fast` is the exception, as it is at (3'): no seat dispatch, no readback
ceremony — you wrote the code, so you and the user talk plainly. Everything
else in this command still applies.

## 5. Read it back, then wait
State the change in one line, in the user's terms, naming the files it will
touch and what the seat said it invalidates. If it changes a rule, **the
readback contains the new rule text** — that text is what the user approves and
what goes into `spec.md` verbatim in step 6.

- The user's word authorizes. **Silence is never consent**; neither is your own
  summary. A 👍 is consent to a readback proposing **one** change — never to a
  readback proposing several (a reaction cannot select which).
- A reply that adds anything the readback did not contain (*"sure, but watch
  out for X"*) is **not** a plain yes: read back the amended change, once more.
- Anything you cannot read as a clear yes → ask, in the thread, in their
  language. **Ambiguity resolves to asking, never to acting.** At (7) an
  ambiguous reply is usually information: the readback was wrong, or the change
  is bigger than you framed it.
- If the change would touch the issue's **acceptance criteria**, the readback
  offers the other door beside it, in neutral words and with its cost — see
  step 7. Not an alarm, not a STOP: a second shape of the same answer.

No confirmation this turn → post the readback, unlock, and report. The user
answers when they answer.

## 6. Act — only on what they confirmed
CR-VIEW first: not open → discard, write nothing, report what never landed (the
user merged mid-turn; surviving items are a follow-up issue's business). Then,
by change class:

- **Doc or comment only** → commit (through the commit sub-agent, below) and
  say so.
- **Code** → commit (through the commit sub-agent, below), then the
  **hand-back rule**
  (`${CLAUDE_PLUGIN_ROOT}/references/workflow.md`): re-run config
  `acceptance_test` for the feature **and** config `test`, capture the output,
  and only then push. Red → the stage-(6) taxonomy (`commands/integrate.md`
  step 5): real bug → fix; harness issue → `qa`, **on `<qa-branch>`, merged back**
  (a hook blocks acceptance-file edits on `<spec-branch>` — that is the road, not an
  obstacle); a failing assertion that faithfully states the contract is the
  **contract-defect** class and it is **never yours to classify as
  "they authorized it"** — that reading would launder any red at the last gate.
  Stop and let the user rule. Cap: config `fix_rounds` attempts (absent → 3;
  `0` → the first red stops), then stop and report — the report names the
  rounds spent and the pattern (*N rounds · class · file*).
  On `track: fast`, a code change re-dispatches `reviewer` on the new commits —
  it is the whole guard that track has.
  A code change that **implements an amended rule** — one the post-integration
  re-entry folded (`spec-answers` step 7), or one this readback approved —
  does not stop at the suite re-run: `qa` re-derives the affected tests on
  `<qa-branch>` from the amended text (merged back), a fresh
  implementation-blind fidelity re-check runs (the fidelity-dispatch
  procedure, `references/next-stage-path-b2.md` B2.7), and only then does the hand-back run
  regenerate the cards. A suite that still asserts the previous rule turns
  green against the wrong contract.
- **Spec semantics** — the change alters what a rule or scenario means → do
  **not** fold it here. LABEL-REMOVE `status: in-user-review`, LABEL-ADD
  `status: in-spec-review`, post the question as a spec-CR thread, and let
  (2a)'s machinery handle it; `/roz-gate:spec-answers` returns the issue here
  when it is answered.
- **A rule changed** → its approved text lands in `<specs_dir>/<n>/spec.md` in
  the **same commit**, provenance `(from review)`. A rule living in code while
  `spec.md` states the old one poisons every later kit, every fidelity review
  and the next feature's spec round — and no redo of this issue reaches it.

One commit per turn, its message citing the comment(s) it answers — made in
a **worktree of the CR's branch**
(`git worktree add $(git rev-parse --git-common-dir)/roz-gate/wt/<branch> <branch>`
after a `git fetch`, `${CLAUDE_PLUGIN_ROOT}/references/workflow.md` → The main
agent → The workspace), where the hand-back rule's test runs also happen,
and made by the **commit** sub-agent: one dispatch, on `helper_model` when set,
`${CLAUDE_PLUGIN_ROOT}/references/commit-brief.md` plus the worktree path,
branch, files and message; it returns one `branch · sha · hook` row and the
pre-commit output stays out of your context; you push from the returned
`sha` (`no-verify:` → say so; `failed:` → stop and report the excerpt);
`git worktree remove --force` it (then `git worktree prune`) when the turn
ends, pushed or not. Then
COMMENT-EDIT the gate-kit comment
(`${CLAUDE_PLUGIN_ROOT}/references/gate-kit.md`): append the exchange to the
decision ledger (§2's shape, unmodified), and if the suite re-ran, regenerate
the evidence cards wholesale from the new output and re-stamp `cards-sha`.
Finally THREAD-REPLY `**[review] · addressed**` with the diff link and the
changed lines quoted.

## 7. The other door — back to intake
When the user judges the issue itself was wrong, starting over is the cheap,
correct remedy, not a failure — say it that way. On their word (they apply it,
you never do): close the CRs, LABEL-REMOVE the `track:` label and every
`status:` label. The issue is the inbox again ((1b)) and the next patrol pass
picks it up.

State the cost once, factually: the merged work is on `<spec-branch>` and
re-derivable — that part is cheap — but their **decision ledger** is their own
rulings, and a fresh intake would re-ask them. Offer to carry it into the new
intake as **prior answers to confirm, not re-answer**; the ledger is already
one comment, already verbatim.

## 8. Unlock and report
LABEL-REMOVE `status: processing`. `status: in-user-review` stays — the issue is
at the user's gate either way, so **(7) has no `blocked` exit**: anything you
could not do is a `**[review] · question**` saying so, and the prefix itself
makes it non-actionable until they reply.

Report per issue: what you answered from artifacts, what you dispatched, what
you read back and is now waiting on them, what you committed and whether the
suite re-ran, and anything that arrived mid-turn (it is next turn's work).
