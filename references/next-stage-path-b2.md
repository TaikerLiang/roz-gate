# next-stage — Path B2

Routed here by `commands/next-stage.md` §4: `track: spec`, no `status:`, the implementation CR
review-clean or merged, no QA CR.
You have read that file's §0–4 (config, forge adapter, branch names,
workspace, invariants, the map); they hold here. The STOP exit and the
one-issue rule are at the end of `commands/next-stage.md`.

## Path B2 — validation (4)+(5q), once the implementation has landed

Entered from an in-flight `track: spec` issue (no `status:`) whose
implementation CR is **review-clean or merged** and which has **no QA CR**
yet — the row the scanner computes as `actionable: next-stage (qa)`. This
path merges the review-clean implementation into `<spec-branch>`, cuts
`<qa-branch>` off the new tip, dispatches `qa` under
`${CLAUDE_PLUGIN_ROOT}/references/qa-brief.md` with guard-blind rule E on,
posts QA's contract-review findings as `[qa]` threads on the spec CR, opens
the QA CR as a draft, and runs the fidelity review (5q). The spec CR
(`<spec-branch>`) must exist; the two Path B checks above already passed at
`ready-for-dev` and are not re-run.

### B2.1 Lock + preconditions
LABEL-ADD `status: processing`. Then, read-only: CR-FIND **in its all-states
form** (`--state all` / `--all`) for `<feat-branch>` and `<qa-branch>`.
- A QA CR exists in any state → not this path's entry: unlock and report
  (an open one is address-review / fidelity-audit / integrate territory).
- No implementation CR → unlock and report (Path B never ran, or its CR was
  closed unmerged).
- The implementation CR `merged` → the implementation is already in
  `<spec-branch>`; B2.2 merges nothing.
- The implementation CR `open` → it must be **review-clean**
  (`workflow.md` (5)): CR-COMMENTS-LIST carries a `**[reviewer] · code-review**`
  comment whose `reviewed-sha:` equals the CR's head (`git ls-remote --heads origin <feat-branch>`),
  **and** THREADS-LIST shows zero open review threads (a thread made only
  of comments `review_ignore_logins` ignores is not one —
  `references/patrol-scan.md` § The ignored-login test). Any of the three
  missing → unlock and report which: no record or a stale one is patrol's
  `code-review` action, open threads are address-review — never merge on
  zero threads alone (#95; #140 ruling 9).

### B2.2 Land the implementation on the spec branch
`git fetch`, then
`git worktree add $(git rev-parse --git-common-dir)/roz-gate/wt/<spec-branch> <spec-branch>`
and work **in that worktree** (`cd` there or `git -C`); a refusal (the branch
is checked out elsewhere) → the STOP exit. First `git merge --ff-only origin/<spec-branch>`:
the worktree starts at the **remote's** tip, never at a stale local ref (a
ref that cannot fast-forward → the STOP exit, naming both SHAs). Then, unless
the implementation CR is already merged, `git merge --no-edit origin/<feat-branch>`
— the implementation and its as-built `technical-spec.md` land together. **Any
conflict** (the usual one: an as-built edit of `technical-spec.md` on
`<feat-branch>` against a `spec-answers` fold on `<spec-branch>`), or a failure
of config `env_sync` → the **STOP exit**: the conflicting files in the
must-read, nothing pushed. Then push `<spec-branch>` — the forge marks the
implementation CR merged. This is the one remote write of the loop that lands
code before a verdict: the verdict is (6)'s, and `<spec-branch>` is the
feature's umbrella, merged to the default branch only at (7).

### B2.3 Cut the QA branch off the new tip
`git fetch`, then create `<qa-branch>` off `<spec-branch>` **in its own
worktree** (`<qa-branch>`: Lookup — a previous run's branch is reused — else
Expand):
`git worktree add $(git rev-parse --git-common-dir)/roz-gate/wt/<qa-branch> -B <qa-branch> origin/<spec-branch>`.
The branch **carries the implementation** — that is the point of the order,
and it is why the next step's blindness is the hook's, not the topology's.

### B2.4 The QA dispatch procedure
- **Contract currency, by you — not blind** (the same step the fidelity
  dispatch takes): THREADS-LIST on the implementation CR and on the spec
  CR. A thread that settled a contract question on the implementation CR is
  the (5) breach — route it to a spec-CR thread through you, LABEL-ADD
  `status: in-spec-review` (the backward transition), and **do not
  dispatch**; the paused side resumes through (2a). A
  `## Contract deviations` entry that changes what a rule `R<k>` means is
  the same stop, raised by you: B2.5's append and thread, role
  `[<the role that declared it>]`, the label, no dispatch. Otherwise assemble two
  lists for the dispatch text: the **amendment list** — every amendment
  agreed in spec-CR threads and issue comments since `technical-spec.md`'s
  last commit, under the heading `Amendment list:`, one line per amendment,
  `<what> — folded at <ID>` or `<what> — unfolded`, or the single line
  `Amendment list: none since <sha>` — and the **deviations**: the
  implementation CR's `## Contract deviations` section, copied **verbatim**
  from its body (CR-VIEW with `body` among the fields) under the heading
  `Contract deviations:` (or `Contract deviations: none`). QA never opens the
  implementation CR — its threads quote the code QA must not see — so the
  copy is how the as-built changes reach it.
- **Blindness is hook-enforced while the dispatch runs** (guard-blind,
  rule E): immediately before the dispatch, write the marker
  `mkdir -p "$(git rev-parse --git-common-dir)/roz-gate" && printf 'issue=<n>\nfeat=<feat-branch>\nread=<path>\nseat=<seat>\n' > "$(git rev-parse --git-common-dir)/roz-gate/fidelity-dispatch"`
  — `feat=` is the bound implementation branch, the ref the hook denies by
  name; one `read=<path>` line per path the `**Test port**` line
  of `technical-spec.md` names (none when it says `none`); `seat=qa` here
  (the hook names the dispatch in its deny message). The dispatch text
  carries the same paths on a line of its own, `Test port: <path>[, <path>]`
  or `Test port: none` — and the line
  `python3 ${CLAUDE_PLUGIN_ROOT}/bin/roz-implementation-dirs` prints, if
  any, exactly as printed (`Implementation: …`: the directories the hook
  denies in place of `src/`; exit 2 is the STOP exit, before the marker).
  Immediately after it returns,
  `rm -f "$(git rev-parse --git-common-dir)/roz-gate/fidelity-dispatch"`.
  While the marker exists, every read of `src/` outside
  `<acceptance_dir>` and the port the marker names, and every git action on
  `<feat-branch>` (or any `feat/` ref), is denied mechanically, with the
  remedy in the message — QA may run `acceptance_test` in its worktree all
  it likes; it may not read the code it runs against.
- Dispatch **qa** in the `<qa-branch>` worktree with
  `${CLAUDE_PLUGIN_ROOT}/references/qa-brief.md` as its contract, the seat's
  R&R row, the two lists and the `Test port:` line. It returns: the
  step-zero **finding batch** (contradictions, untestable clauses, port
  gaps — or `none`), the suite, `test-spec.md`, the result of its last run,
  and whether the suite is **complete**. A red it classified as an assertion
  that disagrees with observed behaviour arrives as a finding, never as an
  edited assertion (QA-4; the fidelity audit checks it).

### B2.5 QA's findings → threads on the spec CR
For a non-empty batch: append each item to `spec.md`'s `## Open Questions`
in the `<spec-branch>` worktree — A3's shape, `Q<k>` assigned append-only by
you, role `[qa]` — commit it through the **commit** sub-agent and push
`<spec-branch>`; then THREAD-POST-INLINE each item verbatim on the spec CR,
anchored to its line (every agent question comment starts with `**[`; the
options are `- (a)` / `- (b)` bullets — rule F). LABEL-ADD
`status: in-spec-review`: the backward transition. The answers fold through
`/roz-gate:spec-answers`, whose mid-flight re-entry resumes `qa` on the
amended contract through the QA resume (B2.9) — or patrol's `resume-qa`,
when that run was interrupted. QA did not stop — every scenario the contract can drive
is already written, a questioned one included (only an undrivable scenario
waits) — so B2.6 still opens
its CR. An empty batch
writes nothing here.

### B2.6 Commit + push + open the QA CR (target = the spec branch)
- Commit the QA branch's files through the **commit** sub-agent — one
  dispatch, on `helper_model` when set,
  `${CLAUDE_PLUGIN_ROOT}/references/commit-brief.md` plus the worktree path,
  branch, files and message — then push from its returned `sha`; a
  `no-verify:` row is said so in the report; a `failed:` row is a STOP with
  its excerpt in the report.
- CR-OPEN-DRAFT for `<qa-branch>` targeting `<spec-branch>`, title
  `test: #<n> black-box (QA)`. **The QA CR opens as a draft.** CR-READY only
  if `qa` reported its suite complete **and** B2.5 posted no thread (no
  `[qa]` thread is open); a partial deliverable, or one waiting on a
  `Q<k>`, stays draft. Draft = QA still working/paused; ready = complete.
  This is the machine-readable signal `/roz-gate:patrol` and
  `/roz-gate:integrate` key on.
- **The description carries no transient status** — no draft reason, no
  open `Q<k>`, no "waiting on": the draft flag and the spec CR's threads
  are the state, and CR-READY sets the flag alone, leaving the description
  as written (#501). It holds what stays true once ready: the suite's
  files, `test-spec.md`, the scenario→test map and the `Test port:` line.

### B2.7 QA fidelity review (5q) on the QA CR
- **Contract currency, by you — not blind.** B2.4's listing is yours and
  stands; re-run THREADS-LIST on the spec CR if B2.5 posted threads — an
  item still open is not an amendment yet. Put the **amendment list** in
  the dispatch text **in this shape**: the heading `Amendment list:`, then one
  line per amendment, `<what> — folded at <ID>` or `<what> — unfolded`; or
  the single line `Amendment list: none since <sha>` when there is none —
  and the `Contract deviations:` block B2.4 copied. A
  mention is not a list — the reviewer aborts on anything else. The
  reviewer verifies them against the contract and never opens the
  implementation CR (its threads quote the code the reviewer must not see).
  The listing is **yours**, in your own context — the scanner's read of the
  CRs while classifying is not this check.
- Dispatch the **reviewer** seat in a **fresh context** (never a
  continuation of B5's), with
  `${CLAUDE_PLUGIN_ROOT}/references/fidelity-brief.md` as its contract and
  the seat's R&R row, in the `<qa-branch>` worktree — a branch that, since 2.0.0, carries the
  implementation, which is why the marker below is what makes the dispatch
  implementation-blind.
- **Blindness is hook-enforced while the dispatch runs** (guard-blind,
  rule E): immediately before the dispatch, write the marker
  `mkdir -p "$(git rev-parse --git-common-dir)/roz-gate" && printf 'issue=<n>\nfeat=<feat-branch>\nread=<path>\nseat=<seat>\n' > "$(git rev-parse --git-common-dir)/roz-gate/fidelity-dispatch"`
  — the `feat=` line is the bound implementation branch, the ref the hook
  denies by name; one `read=<path>` line per path the `**Test port**` line
  of `technical-spec.md` names (Path B's check read it; no `read=` line
  when it says `none`) — the port the hook lets the dispatch read beside
  the suite (#125); `seat=reviewer` here; the dispatch text carries the same
  paths on a line of
  its own, `Test port: <path>[, <path>]` or `Test port: none`, and
  `roz-implementation-dirs`' line as in B2.4. Immediately
  after it returns,
  `rm -f "$(git rev-parse --git-common-dir)/roz-gate/fidelity-dispatch"`.
  While the marker exists, every read of `src/` outside
  `<acceptance_dir>` (a suite under `src/test/…` stays readable — it is
  what the dispatch audits; so is the port the marker's `read=` lines
  name) and every git action on
  `<feat-branch>` (or any `feat/` ref) is denied mechanically, with the
  remedy in the message. The
  brief's "you never read the implementation" stays in the dispatch text —
  the marker is what makes it a fact. This is **the fidelity-dispatch
  procedure** — the contract-currency step, the marker, the dispatch, the
  marker off; every implementation-blind dispatch on `<qa-branch>` uses it
  (the QA dispatch of B2.4 is the same procedure under the QA brief).
- It audits the QA suite's fidelity to the spec (four questions:
  scenario fidelity, vacuous assertions, coverage honesty, over-assertion)
  and posts two-way-cited findings as inline threads on the **QA CR**
  plus one top-level summary comment opening with `**[reviewer] · fidelity**`
  and carrying `reviewed-sha:` — the record that the audit ran, which integrate requires and patrol's
  `fidelity-audit` action produces when B2.7 never did. It covers the
  head it names: a later push to `<qa-branch>` (a QA resume, a fix) leaves
  it stale until a re-check re-stamps it or a fresh audit replaces it
  (#500). Its findings are evidence for the human, never a verdict.

### B2.8 Remove the worktrees, unlock + report
- `git worktree remove --force` both `…/roz-gate/wt/<spec-branch>` and
  `…/roz-gate/wt/<qa-branch>`, then `git worktree prune` — after B2.7's marker
  is gone, never while it is on.
- LABEL-REMOVE `status: processing` only. `status: in-spec-review`, when B2.5
  applied it, stays: the QA CR is the in-flight state and the threads are
  the human's.
- Report: the implementation landed at `<sha>` (or was already merged), the
  QA CR (draft or ready), the `[qa]` threads posted, the open fidelity
  threads. **Next:** the human answers the `[qa]` threads
  (`/roz-gate:spec-answers` folds them and resumes `qa` through B2.9;
an interrupted resume is patrol's `resume-qa`); `qa` addresses the
  QA CR's fidelity threads, and a **fresh implementation-blind reviewer
  dispatch re-checks and resolves** what it is satisfied with (patrol's
  address-review engine — the audited party never closes the audit's
  findings). QA CR ready, audited and thread-clean → `/roz-gate:integrate <n>`
  merges it and runs the recorded verdict. A QA CR with no
  `**[reviewer] · fidelity**` record is patrol's `fidelity-audit`; so is
  an open one whose record is stale (#500).

### B2.9 The QA resume — one procedure, two callers (#495)
Run by `spec-answers` step 7 (mid-flight re-entry, after the last fold) and
by patrol's `resume-qa` action (a resume a killed run left unfinished), each
**verbatim, every step**; the caller already holds `status: processing` and
holds it to step 6. A push is not an outcome — the lock outlives it, so a
run killed anywhere before step 6 leaves a stale lock the holder sees instead of
a state that looks clean.
1. **The marker, first.** `git fetch`, read the **amendment base** —
   `git merge-base origin/<qa-branch> origin/<spec-branch>`, the last
   contract QA received — and ISSUE-COMMENT
   `**[<command>] · resuming qa** — <spec-branch> → <qa-branch> · base <base-sha>`
   (`<command>` is `spec-answers` or `patrol`) before any label moves —
   skip it when the newest `· resuming qa` comment is still outstanding, and
   take `<base-sha>` from that comment instead: after a killed run's merge
   the branches no longer show what QA was owed. It
   says a resume is **owed**, not that QA completed; it is spent by state
   alone: outstanding while the issue wears no `status:` besides the
   `processing` lock and the QA CR is a draft, whatever the branches say.
2. LABEL-REMOVE `status: in-spec-review` if worn — the spec round is over.
   The lock stays.
3. **The implementation catch-up, then the amended tip into QA.** First
   the catch-up **and its review check** (below, #499), so `qa` resumes
   on code the amendment reached. Then `git fetch`, then
   `git worktree add $(git rev-parse --git-common-dir)/roz-gate/wt/<qa-branch> <qa-branch>`
   (a refusal — the branch is checked out elsewhere, a killed resume's
   worktree at that path included — is the STOP exit, removing nothing: the
   must-read names the path `git worktree list` shows). In
   that worktree, first `git merge --ff-only origin/<qa-branch>` — the
   remote's suite, not a stale local ref (a non-fast-forward is the
   STOP exit, naming both SHAs) — then
   `git merge --no-edit origin/<spec-branch>` (a conflict is the STOP exit,
   naming the files). Already up to date is not an error: the merge landed
   before a run died.
4. **B2.4, the QA dispatch procedure, every step**, into that worktree —
   contract currency, the dispatch marker with `seat=qa` on and off, the
   `Test port:` line, `roz-implementation-dirs`' line,
   `Contract deviations:` copied verbatim — with one change: the
   **amendment list** is every `## Open Questions` item whose `**Resolved:**`
   block `git diff <amendment base> origin/<spec-branch> -- <specs_dir>/<n>/`
   adds, one line each (`<what> — folded at <ID>`), naming any `· deferred`
   item resolved by default at re-entry, so `qa` builds to its
   recommendation (`(assumed)`). B2.4's "since `technical-spec.md`'s last
   commit" reads `none` when the fold edited that file.
5. Commit what `qa` changed through the **commit** sub-agent and push
   `<qa-branch>` from the returned `sha`. A clean worktree
   (`git status --porcelain` empty — the suite a killed run already
   pushed) dispatches no commit: push `<qa-branch>` from `HEAD`, and an
   up-to-date remote is not an error. Not an outcome yet.
6. **Record exactly one outcome**, then unlock:
   - **(i) ready** — `qa` reports the suite complete, its finding batch is
     empty, and THREADS-LIST on the spec CR shows **every** thread resolved
     → CR-READY the QA CR (a spec-CR thread made only of comments
     `review_ignore_logins` ignores is left out of that test and stays
     unresolved — `references/patrol-scan.md` § The ignored-login test);
   - **(ii) back to spec review** — a non-empty finding batch → B2.5,
     verbatim (append, commit + push `<spec-branch>`, the threads,
     LABEL-ADD `status: in-spec-review`); the QA CR stays draft. So does
     the catch-up's contract question (below), role `[implementer]`. B2.5's
     `<spec-branch>` worktree is the caller's when it holds one
     (`spec-answers` keeps its own), else the catch-up's; otherwise create it as B2.2 does —
     `git worktree add …/roz-gate/wt/<spec-branch> <spec-branch>`, then
     `git merge --ff-only origin/<spec-branch>` (a refusal or a
     non-fast-forward is the STOP exit);
   - **(iii) STOP** — anything else, **an incomplete suite with no new
     question included** (a draft nobody is working on is the stranded
     state this procedure exists to end) → the caller's STOP exit:
     `status: blocked` alone and its comment, whose resume line is
     **To resume:** clear `status: blocked` — nothing else; patrol's
     `resume-qa` finishes the QA resume. A refused `worktree add` (step 3,
     or (ii)'s) puts the path first: **To resume:** once nothing runs in
     `<path>`, `git worktree remove --force <path>`, then clear
     `status: blocked`; patrol's `resume-qa` finishes the QA resume. A
     merge conflict (step 3) puts the fix first: **To resume:** resolve
     `<files>` on `<qa-branch>` and push, then clear `status: blocked`;
     patrol's `resume-qa` finishes the QA resume. A STOP
     inside (ii) after its first thread posted is a spec round already
     open: **To resume:** clear `status: blocked`, apply
     `status: in-spec-review` — your answers fold through
     `/roz-gate:spec-answers`. A catch-up review with `blocking` findings
     puts them first: **To resume:** push the fix to `<spec-branch>`, then
     clear `status: blocked`; patrol's `resume-qa` reviews the new head and
     finishes the QA resume. The marker stays.
   Each outcome is durable on the forge — the ready flag, the label and its
   threads, the `blocked` label and its comment.
   Then, on every exit, `git worktree remove --force` each worktree this
   procedure created (the `<qa-branch>` one, and a `<spec-branch>` one the
   catch-up or (ii) created), `git worktree prune`, and — for (i) and (ii) — LABEL-REMOVE
   `status: processing`, **last**.

**The implementation catch-up** (#499) — step 3's first move. Since B2.2
the code lives on `<spec-branch>` and the implementation CR is merged, so an
amendment that moves the built code reaches `implementer` here or nowhere.
An implementation CR still open (an issue cut under 1.x) skips it: that
CR's own threads are its road.
- **Classify** each item of step 4's amendment list (read now, from the
  same diff) against the as-built `technical-spec.md`:
  *implementation-moving* — it changes what a rule, a scenario or a `C<k>`
  clause requires of the built code, or it names port work (a control or
  observation point, a Given-state seed); *contract-only* — wording, or the
  spec brought to the as-built contract; *QA-only* — how the suite tests,
  nothing the code does. In doubt → implementation-moving: the seat reports
  conformance, so a wrong *moving* costs one dispatch, and a wrong
  *contract-only* leaves `qa` asserting a rule the code does not yet
  implement. No moving item → go to the review check.
- **Dispatch `implementer`** on `<spec-branch>` in its worktree — the
  caller's when it holds one (`spec-answers` keeps its own); otherwise
  create it as B2.2 does (`git worktree add …/roz-gate/wt/<spec-branch>
  <spec-branch>`, then `git merge --ff-only origin/<spec-branch>`; a refusal
  or a non-fast-forward is the STOP exit) — with the amendment list, the
  moving items marked, the seat's R&R row, and B3's rule: *a contract gap
  the spec docs leave open → stop and report it; never decide it in code*.
  It brings the code, its unit tests, the test port and the as-built
  `technical-spec.md` to the amended rule, or reports *conforms*; an as-built correction it makes lands in
  `technical-spec.md`. Step 4's `Contract deviations:` block carries, after
  the merged CR's section (its body stays as it was), every `C<k>` clause
  `git diff <amendment base> origin/<spec-branch> -- <specs_dir>/<n>/technical-spec.md`
  changes, under `Since the merge (technical-spec.md):` — read from the
  remote at every resume, so a killed run's pushed correction still reaches
  `qa` beside the merged CR's superseded entry. Commit what it changed
  through the **commit** sub-agent and push `<spec-branch>` from the
  returned `sha`; a clean worktree commits nothing. Then the review
  check, question or none.
- **A seat's question** — one the seat raises on a contract gap the spec
  docs leave open (B3's rule) takes exactly one of the two routes below,
  decided by what the build needed: a build that had to settle the gap in
  code to go green (a port shape, a field, a clause no spec doc gives)
  takes the first route, its edits going with the worktree; only a
  green build that needed no contract decision takes the second.
- **A contract question** (#508) — the seat stops without a green build
  (no code, or code that is not green), or with one that relied on a
  contract decision the spec docs leave open: the catch-up commits nothing
  of its own — B2.5's commit names `spec.md` alone, and the seat's edits
  go with the worktree. Skip the rest of steps 3–5 (no merge into
  `<qa-branch>`, no `qa` dispatch) and take outcome (ii) with its questions, role `[implementer]`. Folding the answers re-enters
  `spec-answers` step 7, and this procedure runs again from step 1, on the
  same amendment base.
- **A question after a green build** (#516) — the seat built the
  amendment as the spec docs state it, its tests green, and raises a
  question the build does not depend on: the build stands, and the issue
  does not go back to spec review for it. Commit and push as above; the
  review check's reviewer is handed the question and lists it in the
  record's body, outside the counts, where it waits for (7) with the other findings. When the review check dispatches no
  reviewer (a resumed run: a `blocking 0` record already carries the
  head), COMMENT-EDIT that record yourself and add the question to its
  body the same way, outside the counts. With no record at all (a
  *conforms* catch-up changes no code, so no review runs), post the
  question as the one top-level `**[review] · question**` CR-COMMENT on
  the spec CR, the channel (7) listens on (`spec-answers` §5, step 2). Either
  way the question waits for (7), not in spec review.
- **The review check.** `git fetch`, then when
  `git diff --quiet <amendment base> origin/<spec-branch> -- . ':(exclude)<specs_dir>/<n>/'`
  reports a change (a killed run's pushed catch-up counts) and no
  `**[reviewer] · code-review**` comment on the **spec CR** carries
  `reviewed-sha:` equal to `origin/<spec-branch>`'s head with `blocking 0`:
  dispatch the **reviewer** as B5 does, in a fresh context, on that diff
  with the amendment list. It posts **one top-level** CR-COMMENT on the
  spec CR — `**[reviewer] · code-review**`, `reviewed-sha: <the spec
  head>`, the counts by severity and every finding listed in the body — and
  no inline thread: one on the merged implementation CR would route
  address-review to `<feat-branch>`, one on the spec CR would hold the
  every-thread test of outcome (i) and of patrol's `resume-qa` row; the
  merged CR's own record keeps its head, which integrate §1 reads.
  `blocking` above 0 → outcome (iii), before `qa` resumes; the other
  findings wait in the record for (7). Then back to step 3: `git fetch`,
  `worktree add <qa-branch>`, both merges, before step 4.
