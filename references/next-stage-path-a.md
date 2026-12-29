# next-stage — Path A

Routed here by `commands/next-stage.md` §4: `track: spec` + `status: ready-for-spec`.
You have read that file's §0–4 (config, forge adapter, branch names,
workspace, invariants, the map); they hold here. The STOP exit and the
one-issue rule are at the end of `commands/next-stage.md`.

## Path A — spec refinement (2)

### A1. Lock
LABEL-ADD `status: processing`.

### A2. Branch
**The branch may already exist** — a previous attempt at this stage. Before
the cut, **Lookup** the spec kind of #<n> (`git ls-remote --heads origin`
matched against the template — `references/branch-names.md`). A match →
CR-FIND (all-states form) its CR: **open** → illegal state, **STOP** (someone
is still reviewing it; the gate label is wrong, not the branch); **closed
unmerged, or no CR** → this is a **re-spec**, and the route is the
template's. It carries **`{seq}`** → `<spec-branch>` is **1 + max(`{seq}`)**
over Lookup's matches (Expand — never 1 + the count: a gap in the sequences
makes the count an existing ref, #135); **check the expanded name against
the same `ls-remote` output before the cut** — already present → a
collision, **STOP** naming it, never a silent bump. The previous attempts
stay on the remote, readable in their closed CRs — cite them in the report —
and the cut below proceeds. It carries **no
`{seq}`** → the stale branch is the
human's to remove: **STOP**, and the `blocked` comment and the report carry
the remedy verbatim — `git push origin --delete <spec-branch>` (and `<feat-branch>` / `<qa-branch>` if present) — *the human
runs this; the agent never does*: an agent never deletes or force-pushes a
remote branch, and the previous attempt stays readable in its closed CR
(cite it). The resume line reads: run the delete, then re-apply the gate label; the next pass cuts fresh (the cut
uses `-B`, so the previous attempt's local ref cannot block it).

Create `<spec-branch>` from `<default_branch>` **in a worktree** —
`git worktree add $(git rev-parse --git-common-dir)/roz-gate/wt/<spec-branch> -B <spec-branch> origin/<default_branch>` (`-B`, not `-b`: after a re-spec the previous attempt's **local** `<spec-branch>` ref may survive its removed worktree, and `-B` resets it onto the base; a local ref is not a remote branch — the invariant is untouched; a `-B` refused because the branch is checked out elsewhere is the mutex, a STOP)
— and work there from here on (`git fetch --prune` first — a stale tracking ref would pass the check for a base the forge deleted; then verify `origin/<default_branch>` exists — `git rev-parse --verify -q origin/<default_branch>` — and if it does not, **STOP**: the base the config names is not on the remote; never cut from anything else).

### A3. Spec refinement (NO implementation code)
Write the spec per `${CLAUDE_PLUGIN_ROOT}/references/spec-brief.md` § Writing the spec.

### A4. Commit + push
Dispatch the **commit** sub-agent (the plugin default `general-purpose`, on
`helper_model` from `bin/roz-config --json` when set; it dispatches nothing
itself) with, as its whole prompt,
`${CLAUDE_PLUGIN_ROOT}/references/commit-brief.md` plus the `<spec-branch>` worktree
path, the branch, the two spec docs and the commit message. It returns one
`branch · sha · hook` row; the pre-commit output stays in its context, not
yours. Push `<spec-branch>` from the returned `sha`; a `no-verify:` row is said
so in the report; a `failed:` row is a STOP with its excerpt in the report.

### A5. Open the CR
CR-OPEN from `<spec-branch>` targeting `<default_branch>`, title
`Spec: #<n> <title>`, body: "Stage (2) spec refinement for #<n>. For review.
Closes #<n>" — the (7) merge of this CR is the signature that closes the
issue; where the forge does not close on it, patrol's close-out does.

### A6. Post open questions as inline review threads
**Sweep first:** per `${CLAUDE_PLUGIN_ROOT}/references/spec-brief.md` § Writing the spec,
its **Sweep first** paragraph. Then, for EACH item
in the `## Open Questions` section of `spec.md`:
THREAD-POST-INLINE on the spec CR, anchored to that item's line in
`<specs_dir>/<n>/spec.md`, body = **the item verbatim** (title line, blank
line, question, option bullets with the marked recommendation, italic why —
A3 already shaped it).
- **Every agent question comment MUST start with `**[`** — `/roz-gate:spec-answers`
  uses that marker to tell agent comments from the user's replies. The A3
  title line satisfies this by construction.
- For **(story-level)** items, end the body with one more italic line: *"If
  your decision changes the user story, I will mirror a note to issue #<n>."*

### A6b. Post the spec-gate kit
Assemble the **spec-gate kit** per
`${CLAUDE_PLUGIN_ROOT}/references/gate-kit.md` (blind-spot header,
issue-delta topped by its must-see items, decision ledger — ledger
entries exist only if intake carried rulings) and post it as **one
top-level comment** on
the spec CR. This comment is the kit's permanent home — every later
update edits it in place (COMMENT-EDIT), never posts a sibling.

### A6c. Remove the worktree
`git worktree remove --force $(git rev-parse --git-common-dir)/roz-gate/wt/<spec-branch>`
then `git worktree prune` — `<spec-branch>` is on the remote; nothing local stays.

### A7. Flip labels — only AFTER the CR and threads are created
LABEL-REMOVE `status: ready-for-spec` and `status: processing`;
LABEL-ADD `status: in-spec-review`.

### A8. Report
Print the CR URL and the list of open-question threads. Never write code beyond
the two spec docs. **Next:** the user answers the threads;
`/roz-gate:spec-answers` folds them in; when all are resolved, the user
applies `status: ready-for-dev`.
