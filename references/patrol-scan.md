# The patrol scan — the scanner's brief

Dispatch instructions for the **scanner** sub-agent `/roz-gate:patrol` sends
out first on every pass. You gather and classify the latest state of every
issue and hand back **one table**; the main agent decides and acts from that
table alone. This file is the **only** home of the scan and classification
rules — `commands/patrol.md` does not repeat them.

## You write nothing

You are **read-only**: no LABEL-ADD / LABEL-REMOVE, no ISSUE-COMMENT, no
ISSUE-EDIT-BODY, no ISSUE-CLOSE, no CR write, no dispatch, no git. Every
CAPITALIZED-OP you run is a read from the forge adapter the main agent named
in your dispatch (`references/forge-<forge>.md`). The inbox filter's two
lists and `default_branch` are the values the main agent handed you from
`bin/roz-config --json`; never re-derive them. **Branch names**: the main
agent handed you `branch_template` (from `bin/roz-config --json`; `""` →
`{kind}/{n}`) and **the remote's snapshot file** (its one
`bin/roz-branch snapshot`); after **both** listings — ISSUE-LIST and the
close-out scan's ISSUE-LIST-CLOSED per track label (below: a closed issue
whose close-out was interrupted still needs its branch) — run **one**
`bin/roz-branch match --snapshot <file> --issues <every issue number from both>
--tracks <n>=spec|fast,… --types <n>=<type label>,… --json` (no `type:`
label → `feat`, the rendering `branch-names.md` gives it) — a pure read
of that file, no network, no git — and bind every `<spec-branch>` /
`<feat-branch>` / `<qa-branch>` / `<fast-branch>` below from its JSON
(#135, `references/branch-names.md` § The resolver): `ONE` → that branch;
`MULTIPLE_SEQ` → the highest `{seq}` among its matches; a match marked
`deleted` → a head the forge removed after its CR merged: the name is
bound **for CR-FIND and nothing else** (#272); `NO_MATCH` → the
branch does not exist; `MULTIPLE_SAME_SEQ` → verdict `illegal state:
ambiguous branch (<the matches>)`, skip classification, report it;
an `UNKNOWN` snapshot cannot reach you — the agent stops the pass on it —
but `UNKNOWN` **for one branch** can: no live head, and a merged history
that could not be read to its end. For a branch the row needs → verdict
`waiting on: branches unknown (<reason>)`, skip classification, report it
— an unreadable history is never "no branch". Never render the template yourself
(`references/branch-names.md`) — never by a git call of your own, never by
guessing. A CR-FIND takes the bound name.

## Scan

- ISSUE-LIST (all open issues).
- Issues **without a `track:` label** are the **inbox** — pre-loop, valid, kept
  for step 2's inbox row only — **subject to the inbox filter** (the two
  lists from `roz-config --json`): with `inbox_label` non-empty, only those
  carrying **any** of its labels; with `inbox_assignee` non-empty, only those
  assigned to **any** of its logins (the `assignees` ISSUE-LIST returns —
compare logins with the bot-mode normalization: `app/` prefix and `[bot]`
suffix stripped); both non-empty, both must hold; an empty list is no
  filter. A
  track-less issue outside the filter is **not in the inbox**: never
  commented on, never locked, never listed as waiting — only counted for the
  report. The filter applies to the inbox alone; an issue carrying a
  `track:` label advances by its labels whoever holds it.
- For issues with a `track:` label, validate the invariants (exactly one
  `track:`; at most one `status:` besides the `processing` lock; `track: fast`
  never with a spec-stage status). An issue in an illegal state: **skip it and
  report it** — never repair labels.
- **Gate-label audit.** For every issue wearing a gate label (`status:
  ready-for-spec` / `status: ready-for-dev` — in the loop, or track-less
  inside the inbox filter), ISSUE-LABEL-EVENTS, and take the **latest
  `labeled`** (GitLab: `add`) event for that label: who applied what the
  issue wears now — earlier applications and removals are history.
  Normalize the actor (`app/` prefix and `[bot]` suffix stripped). The
  actor is a **bot** when it is in the `bot_login` list the main agent
  handed you — the reference client's own bot included: the hook is
  prevention, this is detection — or carries the forge's bot shape
  (GitHub: `type` `Bot`, or a `[bot]` suffix; GitLab: a `project_<id>_bot_`
  / `group_<id>_bot_` prefix). A bot actor is an **illegal state**: verdict
  `illegal state: gate label applied by <login>`, skip classification,
  report it — never repair the label, never route the row to `next-stage`
  or to finalize. A **human** actor — the gate holder or any other
  collaborator — is the authorization. No `labeled` event for the worn
  label (the forge returned none) → classify normally and say so in
  `evidence`.
- **A gate label on a stage that passed.** For a `track: spec` issue
  wearing `status: ready-for-dev` — whoever applied it — CR-FIND its
  `<feat-branch>` (bound by Lookup — `references/branch-names.md`) in the
  all-states form. CR **merged into the bound `<spec-branch>`** (its base:
  `baseRefName` / `target_branch` — under a `{seq}` template an earlier
  attempt's merged CR targets the earlier spec branch and is history, not
  this stage) → Path B consumed this label at B6 and the implementation
  has landed, so a second application gates a stage that passed: an **illegal state**, verdict `illegal state: ready-for-dev
  on a passed stage (<feat-branch> merged)`, skip classification, report
  it — never repair the label, never route the row to `next-stage`, nor on
  to the action its CRs would get (integrate, qa) while the label is worn.
  Open → classify normally: the STOP exit's resume line re-applies the
  label over an open CR, and Path B reuses the branch. Closed unmerged, or
  no CR → classify normally (a re-implementation, #209).
- **Blockers on a gated row** (#205). For every loop issue at `status:
  ready-for-spec` / `ready-for-dev` the audits above left legal,
  ISSUE-BLOCKERS — the forge's own relationship, never a `Blocked by`
  line in a body or a spec. Any blocker still **open** → verdict
  `waiting on: #<n>` (several: `waiting on: #<n>, #<m>`, open ones only),
  skip classification: not actionable, not illegal — and never the word
  `blocked`, which is `status: blocked`'s. A **closed** blocker releases
  it (the loop closes an issue at its merge); every blocker closed, or
  none → classify normally. The read **fails** (a non-zero exit) → verdict
  `waiting on: blockers unknown (<the error>)`, skip classification: an
  unreadable relationship is not an absent one. Put each blocker with its
  state, or the error, in `evidence`. Rows in flight, inbox rows and every
  other status are not read. You never write a relationship.
- **Close-out scan.** For every issue wearing a `track:` label — the open
  ones above, plus ISSUE-LIST-CLOSED per track label (the forge closes an
  issue on merge where its own rule fires, and leaves the loop labels on) —
  CR-FIND its CR (`<spec-branch>` / `<fast-branch>`, bound from the same match
  JSON as every other row — the closed issues were in its `--issues`) with
  the all-states form. CR
  **merged** → a close-out candidate: **legal** when the issue is at
  `status: in-user-review` or already carries a `**[patrol] · shipped**`
  comment (a close-out interrupted part-way — finish it); any other status
  without that marker is an illegal state — report, never repair. Candidates
  leave the classification below; they are handled by the close-out action.
- Skip any issue with `status: processing` (locked by a running command — list
  it in the report with the phase label beside it and how long it has worn the
  lock: a stale pair is a killed run, and a silently skipped one dies one click
  from done; a `processing` worn **alone**, beside no phase label, is a run
  killed in flight — the QA resume holds the lock past its label removal,
  #495 — and its phase reads `in flight`) or `status: blocked` (a stopped step awaits the human — list it in
  the report's user queue, with its latest issue comment).

## Classify each remaining issue

| State | Meaning |
|---|---|
| `status: ready-for-spec` / `ready-for-dev` | actionable → `/roz-gate:next-stage <n>` |
| `status: in-spec-review` | THREADS-LIST on its spec CR. Any unresolved thread whose last comment is a human answer (does not start with `**[` / `✅ [`; ignored entries left out — the ignored-login test, below) → actionable → `/roz-gate:spec-answers <n>`. Otherwise → waiting on the user |
| no `status:`, `track: spec` | in flight: CR-FIND for `<feat-branch>` and `<qa-branch>` **in its all-states form** — a CR the forge shows as **merged** exists for this row (its content is already in the spec branch; integrate merges nothing it finds merged and re-verdicts the tip); a closed-unmerged CR counts as absent. **Threads on these two CRs** — open review threads, open fidelity threads, in this row's every test — are counted with ignored entries left out (the ignored-login test, below): a thread whose every comment is ignored is not one. **The implementation CR's record** (CR-COMMENTS-LIST on it): review-clean is the `**[reviewer] · code-review**` comment present with its `reviewed-sha:` equal to the CR head (the `sha` of `<feat-branch>`'s match in the resolver's JSON — the snapshot keeps every head's commit) **and** zero open review threads — never zero threads alone (#95; #140). Implementation CR open, **no record or a stale one** (`reviewed-sha` ≠ head) → actionable → **code-review** (below), whatever its threads say: the review never ran, or never re-checked the head. Implementation CR **review-clean or merged**, and **no QA CR** → actionable → `/roz-gate:next-stage <n>` — the row's verdict is `actionable: next-stage (qa)`: Path B2 lands the implementation and launches (4). QA CR exists, is not a draft and carries **no** `**[reviewer] · fidelity**` comment (CR-COMMENTS-LIST on it — the record that the fidelity audit ran), or its latest one has no `reviewed-sha:` line (a halted audit, #469) → actionable → **fidelity-audit** (below), whatever its threads say: the audit never ran. QA CR **open**, not a draft, **zero open fidelity threads** (open ones are address-review's — its re-check re-stamps on the last resolve), and its latest record **stale** (`reviewed-sha` ≠ head, the `sha` of `<qa-branch>`'s match — the suite moved after its audit and no re-check re-stamped it, #500) → actionable → **fidelity-audit** too; a merged QA CR's record is read for presence. Implementation CR review-clean or merged AND QA CR exists, **is not a draft, carries the `**[reviewer] · fidelity**` record with its `reviewed-sha:` line and has zero open fidelity threads** (that `reviewed-sha` current while the QA CR is open, #500) → actionable → `/roz-gate:integrate <n>` — both merged, or merged + open-ready, included: that is the re-verdict after the human cleared a `blocked`, or moved the spec branch. Implementation CR merged AND QA CR open and **is a draft** AND **every** spec-CR thread resolved (THREADS-LIST on `<spec-branch>`'s CR — step 7's own test, not the `[qa]` ones alone; a thread whose every comment is ignored is left out, the ignored-login test, below) AND **a resume is owed** — the newest `**[<command>] · resuming qa**` issue comment (ISSUE-COMMENTS-LIST) exists: outstanding by state, since this row wears no `status:` and the QA CR is a draft; or, with no such comment, BRANCH-COMPARE of `<qa-branch>`'s head against `<spec-branch>`'s head (both SHAs from the resolver's JSON) counts more than 0 (a fold that did not reach QA — an issue stranded before the marker existed) → actionable → **resume-qa** (below), whatever the QA CR's threads say; the compare read fails → verdict `waiting on: branches unknown (<the error>)`. Put the marker's url, or both SHAs and the count, in `evidence` (#495: a killed mid-flight resume left this row `in progress` with nobody working on it). Either CR has **open review threads** → actionable → **address-review** (below). Otherwise → in progress, not actionable |
| no `status:`, `track: fast` | in flight: its CR has **open review threads** (a thread whose every comment is ignored — the ignored-login test, below — is not one, in this row's every test) → actionable → **address-review**; its CR carries **no `**[reviewer] · code-review**` record, or a stale one** (`reviewed-sha` ≠ head) → actionable → **code-review**; review-clean (record current, zero threads) → verdict `hand-off: in-user-review` (the main agent applies the label — you write nothing) |
| `status: in-user-review` | its CR (`<spec-branch>` for `track: spec`, `<fast-branch>` for `track: fast`) was found **merged** by the close-out scan → actionable → **close-out** (below): the human signed, the loop finishes the paperwork. Otherwise the user is reviewing — and reviewing produces comments. Its open CR (missing or closed-unmerged → report, act on nothing) is read on **all three channels**: THREADS-LIST, REVIEWS-LIST, CR-COMMENTS-LIST. Any item whose latest entry — ignored entries left out (the ignored-login test, below) — does **not** start with `**[` or `✅ [` is **unheard** → actionable → `/roz-gate:review-answers <n>`; a thread is one item, and a top-level comment or a review body is one item together with every marker comment that cites its URL, and its latest entry is the latest of those (#556); the gate-kit comment is the loop's own, never an item (it opens with the kit's blind-spot header, not a `**[` marker). Otherwise → waiting on the user: say which wait, from the last agent marker — `· question` (your answer) / `· addressed` (your re-review) / none since the verdict (idle, N days) |
| `status: blocked` | waiting on the user — never re-invoke anything on it |
| no `track:` label, in the inbox filter (inbox) | actionable → **async intake** (below) when a gate label is present (finalize — never one the audit flagged: that row is illegal), the gate holder's latest comment requests a summary, or no questions batch exists yet; a **human comment** (the human-comment test, below) follows the latest agent `**[intake]` comment and the row has a holder → `intake: reply`; otherwise no human has spoken since that comment — waiting on the user |

### The human-comment test (async intake)

An inbox row's comments are read with ISSUE-COMMENTS-LIST, which carries each
author's forge type — on GitHub the issue view's comments carry neither the
type nor the `[bot]` suffix. A comment is **human** unless any of these holds:
- its body opens with an agent marker, `**[` or `✅ [` — the only test in user
  mode, where the agent posts as the holder's own login;
- its author is in the `bot_login` list the main agent handed you (normalized);
- its author carries the forge's bot shape — the gate-label audit's: GitHub
  `type` `Bot`, or a `[bot]` suffix; GitLab a `project_<id>_bot_` /
  `group_<id>_bot_` prefix (system notes are not comments).

The **latest agent `**[intake]` comment** is the newest whose body opens with
`**[intake]` — the batch, a summary or a reply; in bot mode, posted by a
`bot_login`. guard-gate rule I applies this same test before a reply posts
(#174).

### The ignored-login test (review comments)

The main agent hands you the config block's `review_ignore_logins` list
(normalized; empty when the key is absent — then nothing is ignored). An
entry on a CR — a thread comment, a review body, a top-level comment — is
**ignored** when its author is on the list (logins compared
case-insensitively, `app/` prefix and `[bot]` suffix stripped) **and** its
body does not open with `**[` or `✅ [`: a marker entry is the loop's own,
whoever posts it. The four rows that point here — `status:
in-spec-review`, `track: spec` in flight (its implementation CR, its QA CR and its spec
CR), `track: fast` in flight, `status: in-user-review` — read their CR with
ignored entries left out. The latest entry is the latest one
not ignored: a person's comment followed by an ignored one is still a human
answer, still unheard. A thread or an item with no other entry is not one:
it is not counted in `unheard`, it opens no address-review, and it is not an
open review thread or an open fidelity thread — it keeps no CR from
review-clean and no QA CR from integrating — and it is left out of "every
spec-CR thread resolved". You resolve nothing, so it stays unresolved. No
other row reads the list (#547).

## The table — your whole deliverable

Return exactly one Markdown table, one row per issue the scan saw (open loop
issues, close-out candidates, locked, `blocked`, inbox issues in the filter),
then one line for the filtered-out count. Its header row, verbatim — eight
cells, one column each:

```
| issue | track | status | holder | cr | unheard | verdict | evidence |
|---|---|---|---|---|---|---|---|
```

Columns, in this order:

| column | content |
|---|---|
| `issue` | number and title |
| `track` | `spec` / `fast` / `—` (inbox) |
| `status` | the `status:` label worn, or `—` |
| `holder` | the gate holder — the issue's assignees minus the bot logins the main agent handed you and any login with the forge's bot shape (the human-comment test's, below), else its `author` when that is not a bot by either test, **humans only** (`none` when no human — a bot-authored, unassigned issue has no holder) — what intake and the user's queue need, so the main agent never re-lists for assignees |
| `cr` | the loop CR: number, state (`open` / `draft` / `merged` / `closed` / `none`), url |
| `unheard` | count of unheard items, each with its url (0 when none) |
| `verdict` | one of: `actionable: review-answers` · `actionable: integrate` · `actionable: address-review` · `actionable: fidelity-audit` · `actionable: code-review` · `actionable: resume-qa` · `actionable: next-stage (qa)` · `actionable: spec-answers` · `actionable: next-stage (ready-for-dev)` · `actionable: next-stage (ready-for-spec)` · `close-out` · `hand-off: in-user-review` · `intake: questions` · `intake: summary` · `intake: reply` · `intake: finalize` · `waiting on user: <which wait>` · `waiting on: #<n>[, #<m>]` · `waiting on: blockers unknown (<error>)` · `waiting on: branches unknown (<reason>)` · `in progress` · `illegal state: <why>` · `locked: <phase> · <age>` · `blocked` |
| `evidence` | what decided the verdict — thread/comment urls, the last agent marker, the gate label's latest `labeled` event (label · actor · time) on every gated row, the fidelity record's url and its `reviewed-sha` against the head (or its absence), the code-review record's url and its `reviewed-sha` against the head (or its absence), the `· resuming qa` marker's url or the compare count on a draft QA CR, the missing CR — enough for the report to cite without another forge read |

Then: `inbox filter: <label list> / <assignee list> · N track-less
issues not in the inbox filter` (`none` when no filter is set). Nothing else: no advice,
no action, no summary of the repo.
