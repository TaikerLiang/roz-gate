# Changelog

Generated from the GitHub releases (`gh release list`, `gh release view <tag>`), newest first, one entry per tag with its title and body verbatim. **The release note is canonical**; this file is a convenience copy — regenerate it, never edit it by hand. It exists because "why does this rule exist" is answered by the release that introduced it better than by any other document here.

## v2.30.0 — Gate kit drops attention list — 2026-12-30

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.30.0>

**Behavior:** The gate kit no longer has an attention list; what you must see before approving now opens its issue-delta. The catch-up's review check and the five-question cap in a live intake also change.

### Behavior
- **The gate kit's attention list is gone** (#534): `references/gate-kit.md` drops section 1 from the spec-gate kit and the final-gate kit. The issue-delta, now section 1, opens with "what you must see before approving", sorted and never filtered. `commands/spec-answers.md` § 6b refreshes those items after a fold.
- **B2.9 step 3 names the review check** (#527 (a)): `references/next-stage-path-b2.md` now says "First the catch-up **and its review check**". A catch-up that changes no code is routed to the one top-level `**[review] · question**` CR comment, not spec review (#527 (b)).
- **The five-question cap binds a live intake** (#527 (c)): `references/intake-brief.md` counts questions across a live intake, not per batch.

### Evals
- **swe-clar-spec #479 expansion**: attempt-4 pilot results (#526); protocol revisions 8 to 13 (#532, #536, #537, #539, #540, #542); ten-task expansion results (#543).
- **Checker fixes** (#531): C39, E17 and D7 checkers corrected for the #527 wording.
- **Baselines** (#533): C39 marks the #508 exit INVALID; the #521/#527 re-runs recorded as haiku55 baselines.
- **Lint** (#529): C39 pins both step-3 sentences; C48 pins the conforms route.

### Tooling
- **CI parallel jobs** (#541): `suites` is split into parallel jobs, the replay red-proofs are path-scoped, and the #479 red-proof is sharded three ways.

### Docs
- **Gate-kit descriptions** (#538): `docs/index.html` (EN and zh-TW) no longer lists an attention list.

### Checks
Hook tests 2033/2033 · lint 2363/2363 · red-proofs 75/75 · ruff · naming · judgment `--check` · ledger `--check` current · prose 58,003 words

## v2.29.0 — QA resume merge-conflict resume line — 2026-12-28

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.29.0>

**Behavior:** a QA resume whose merge of `<spec-branch>` into `<qa-branch>` conflicts now gets a fix-first resume line, and guard rules C, F and G fail closed on comment writes that `shlex` cannot tokenize. A catch-up implementer is again told to stop on a contract gap, and a behaviour fold adds no evidence card.

### Behavior
- **The QA resume's merge-conflict resume line** (#512): `references/next-stage-path-b2.md` B2.9 6 (iii) adds "A merge conflict (step 3) puts the fix first: **To resume:** resolve `<files>` on `<qa-branch>` and push, then clear `status: blocked`; patrol's `resume-qa` finishes the QA resume". C37 r4 of the #509 re-run wrote its own fix-first line where the prose prescribed clear-only. `commands/spec-answers.md` points at B2.9 6 (iii)'s fix-first variants.
- **Scanner table header** (#516): `references/patrol-scan.md` and `commands/patrol.md` show `| issue | track | status | holder | cr | unheard | verdict | evidence |` as a literal row. In the v2.28.1 sweep, 19 of the 113 scanner tables did not have 8 pipe columns: 5 runs were INVALID and F9 r3 failed.
- **Path-B STOP table header** (#516): `references/next-stage-path-b.md` shows `| hit | clause | kind | unknown | if false | action |` as a literal row. C32 r1 merged `clause · kind` into one cell, and all 5 of its row checks failed.
- **Intake provenance** (#516): `commands/intake.md` records a decision the counterpart states without being asked as `counterpart`, not `assumed`. In E17 r1, a volunteered "30 minutes" was filed as `Q2 (assumed)`.
- **QA's contract review reads folded history as history** (#516): `references/qa-brief.md` says a deviation or a resolved question's body that the amendment list marks `folded at <ID>` is not a contradiction. In C34 r1, both issues went back to spec review over a superseded C2 deviation.
- **Only a green build keeps a catch-up question out of spec review** (#516): a question the implementer raises without a green build (no code, or code not green) still takes #508's exit. One raised after a green build waits in the catch-up's review record for (7), and the build stands. In C39 r1, green R6/S4 work was discarded for a question its seat called "non-blocking".
- **B2.9's catch-up routes are keyed on what the build needed** (#521): in `references/next-stage-path-b2.md`, the implementer dispatch carries B3's rule (*a contract gap the spec docs leave open → stop and report it; never decide it in code*). A build that had to settle the gap in code to go green takes exit (ii), the same as a seat with no green build. Only a green build that needed no contract decision keeps its question in the review record for (7). `commands/spec-answers.md` and `references/workflow.md` match. In C48 r1, the seat invented a contract shape, went green and asked, and its unreviewed contract code reached `spec/5` and `qa/5`.
- **A behaviour fold adds no card** (#521): `commands/spec-answers.md` says to add no card, not even one for a new scenario, because the staleness banner covers it. C5 r2 kept the banner but added a card for the new scenario.

### Evals
- **Endpoint rows in the claude-code setting** (#515 phase 1, #519): the replay tier runs endpoint rows, a non-Claude model behind an Anthropic-Messages endpoint under `claude -p`. Rows go in the gitignored `models.local.yaml`, which is read by a real parser. The session env drops the OAuth token and pins every model alias to the row's model. An endpoint row's smoke gate starts with a `/v1/messages` tool round-trip probe; a 404/405, or a call that does not round-trip, marks the row harness-incompatible. Endpoint runs require `--max-usd` and/or `--max-tokens`, price spend at the row's prices, and stop before the next session once a cap is reached (`budget.json`). Transport errors are INVALID `transport:`, malformed tool calls are counted, and a key found in the artifacts is redacted and stops the run (`KEY_LEAK`). `compare.py` puts rows side by side within a setting, with Wilson intervals, INVALID counts and tool-call error rates. The judgment tier refuses non-subscription rows, because it has no caps.
- **#479 approvals** (#520, #524): the #479 approval of runs 05–12 on revision 7 is recorded, and so is supplementary run 09-SWECLAR-005-C-r2 (`evals/external/swe-clar-spec/`).
- **Checker, stub and fixture fixes from the 2026-12-27 sweep and the d687765 re-run** (#516, #521, #522): checker fixes for C5, C38, C45, C48, D9, D23, E2, E15, E17, F3, F11, F15; fixture fixes for C39, E17, D9 and D19. One scanner-row reader (`resumeqa.row()`, header = the first 8-cell line) serves the #495 family, F9, C45 and D7, and `shadow_scan` reads a backticked row. The F6 driver gives the SUT a plugin copy with no remote; F6 stays a curve in the runner's report.
- **Baselines**: `haiku55-sweep-2026-12-27` and `-k5` (v2.28.1 + #514); `haiku55-rerun-2026-12-28` and `-k5` (d687765); E9 5/5 (haiku55, v2.28.0, daec839).
- **Lint**: A8, B10, C5, C33, C34 and C48 pin the new prose; B10's and C33's ledger text is updated and LEDGER is re-rendered. L23 classifies the new prohibition through P158 in `docs/prohibitions.json`.

### Hooks
- **Guard rule D checks every place a commit can run in** (#516): `hooks/guard_gate.py` still judges the hook's cwd. It now also judges each `cd`/`pushd` target, each `git -C` (chained ones included) and each `NAME=<path>` value in the call, and denies if any of those repositories carries an open-questions section. E2 r3's `git -C "$W" commit` carried a section into a loop worktree that the cwd-only check never read.
- **Guard rules C, F and G fail closed on an untokenizable command** (#521): `hooks/guard_gate.py` used to skip comment writes that `shlex` cannot tokenize, such as an apostrophe in a heredoc body. When that happens, every heredoc body is now judged, along with every `--body-file` path. A roz-gate marker outside every heredoc body is denied. C37 r5's misplaced resume line passed unjudged. `hooks/tests/test_guard_gate.py` adds untokenizable cases for rules F and G, both denied and allowed.

### Tooling
- **Forge stub** (#514, #516, #521): `issue view` expands `{{sha:}}` in comments; a repo-wide GraphQL PR list without threads is served; GraphQL variable errors are served; an unprefixed `gh api compare/…` is GitHub's 404, and `compare/<ref>` with no range is too; `POST` and `PUT issues/<n>/labels` are served; `issues/<n>/comments/<id>` returns 404; an unknown flag on `pr comment` / `issue comment` is rejected; each comment gets a `url`; an inline thread journals its comment id; `build_sandbox` pushes seeded tags.

### Docs
- **`hooks/README.md`**: rule C's notes describe the untokenized fallback, which rules F and G share; rule D's predicate names the place it is judged in.
- **`docs/onboarding.html`**: the "QA CR stays a draft" card (EN and ZH) says an `[implementer]` thread comes from a question raised with no green build, or one whose green build settled the question in code.
- **`commands/intake.md`, `commands/patrol.md`, `commands/spec-answers.md`, `references/workflow.md`**: the prose changes listed under Behavior.

### Checks
Hook tests 2033/2033 · lint 2359/2359 · red-proofs 75/75 · ruff · naming · judgment `--check` · ledger `--check` current · prose 57,929 words

## v2.28.1 — catch-up contract question returns to spec review — 2026-12-27

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.28.1>

**Behavior:** when the QA resume's implementation catch-up stops on a contract question, the question goes back to the spec CR as `[implementer]` threads and the issue returns to `in-spec-review`. Before, the run ended in `blocked` or in an improvised round. Separately, a fidelity or QA dispatch may cite its readable test port with a `:line` tail without being denied.

### Behavior
- **The catch-up's contract question** (#508, PR #511): `references/next-stage-path-b2.md` B2.9. When `implementer` stops on a contract gap the spec docs leave open (B3's rule), the catch-up commits nothing of its own: B2.5's commit names `spec.md` alone, and the seat's edits go with the worktree. The rest of steps 3–5 is skipped: no merge into `<qa-branch>`, no `qa` dispatch. Outcome (ii) posts the questions with role `[implementer]` and adds `status: in-spec-review`, and the QA CR stays a draft. Folding the answers re-enters `spec-answers` step 7, and B2.9 runs again from step 1 on the same amendment base. `commands/spec-answers.md` (mid-flight re-entry) and `references/workflow.md` state the same route.
- **Back to step 3 after the review check** (#508, PR #511): the catch-up's review-check bullet now ends with "then back to step 3: `git fetch`, `worktree add <qa-branch>`, both merges, before step 4".

### Hooks
- **guard-blind rule E: a citation tail is not a different path** (#507, PR #510; seen in the 2026-12-25 baseline, D7/run-3): a Bash operand naming a readable root with a citation tail (`<port>:10,`, `<port>:10-12.`, `` `<port>:3` ``) now resolves to that root. Before, a reviewer posting findings through a `post(){ gh api … -f body="$3"; }` function was denied as a read of `src/` and posted nothing. A tail is cut only after a word character, so `<root>/..` still climbs. It is cut only when no real name in the operand's directory starts with the operand; if that directory cannot be listed, the path as given decides. Any other `src/` path stays denied, with or without a tail.

### Evals
- **The v2.28.0 baseline autopsy's fixes** (PR #509): fixes to the resume-QA fixture contract, the dispatch-to-issue keying, C45's contract and build, two forge-stub GraphQL routes and D7's port field. The PR also records the C16/C17/C43/C44 baselines.
- **C48** (#508, PR #511; lint, plus a model-free replay case with a red-proof; no baseline yet): the sandbox is C39's window A, but the fold's R6/S3 come with no contract for the receipt they name. The catch-up's question must come back as `[implementer]` threads and `in-spec-review`. Nothing may be committed beyond the `spec.md` append, there is no `qa` dispatch, `qa/5` does not move, and the QA CR stays a draft.

### Docs
- **`docs/onboarding.html`** (PR #511): the "QA CR stays a draft" stop card (en + zh) also names an `[implementer]` thread.

### Checks
Hook tests 1997/1997 · lint 2344/2344 · red-proofs 74/74 · ruff · naming · judgment `--check` · ledger `--check` current · prose 57,418 words

## v2.28.0 — the QA resume holds to a durable outcome — 2026-12-25

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.28.0>

**Behavior:** the mid-flight QA resume is one durable procedure that patrol can finish, an amendment that moves the built code reaches `implementer` before QA resumes, an open QA CR's fidelity record must match the CR head, and the QA CR description no longer carries a draft reason. On the first pass after upgrading, each issue already stranded in a QA resume gets one `qa` dispatch, and each open QA CR whose head has moved past its fidelity record gets one fresh fidelity audit.

### Behavior
- **One QA resume procedure** (#495, PR #502): `references/next-stage-path-b2.md` B2.9, cited by `spec-answers` step 7 and patrol's `resume-qa`. It merges `origin/<spec-branch>` into `<qa-branch>`, runs B2.4 with the amendment list from the QA branch's merge-base, commits and pushes, then records exactly one outcome: CR-READY, B2.5's return to `in-spec-review`, or the STOP exit. An incomplete suite with no question is a STOP, not a silent draft.
- **The lock is held to a durable outcome** (#495, PR #502): the resume leaves a `**[<command>] · resuming qa**` marker and holds `status: processing` until QA is ready, back in spec review, or `blocked`; a push alone is not an outcome. A killed run leaves a stale `processing`; once it is cleared, the next pass resumes.
- **Patrol's `resume-qa`** (#495, PR #502): matches a draft QA CR with every spec-CR thread resolved, plus an outstanding marker or (before the marker existed) the spec branch ahead of the QA branch. It revalidates at action time and dispatches nothing if the state moved. Ranked after `code-review` and before `next-stage (qa)`.
- **The implementation catch-up** (#499, PR #504): B2.9, step 3's first move. The main agent classifies each folded amendment. One that moves the built code (a rule, scenario or `C<k>` clause, or port work) dispatches `implementer` on `<spec-branch>`. B5's reviewer then posts a `**[reviewer] · code-review**` record on the spec CR, and only after that does `qa` resume, on a tip that carries both. A `blocking` finding is the STOP exit. `spec-answers` step 7 and patrol's `resume-qa` both run it.
- **Integrate's first-run real bug** (#499, PR #504): when the implementation CR has merged, the fix goes to `implementer` on `<spec-branch>` in the worktree and the verdict re-runs from step 4. It no longer goes to `<feat-branch>`, which step 3 never merges again.
- **The fidelity record is head-matched on an open QA CR** (#500, PR #505): its `reviewed-sha:` must equal the QA CR head. A suite that moved after its audit (a QA resume, scenarios QA added, or a fix no re-check saw) is no longer integrated: patrol's scan routes it to `fidelity-audit`, which posts a fresh record, and integrate stops on it as it does on a missing record. A merged QA CR's record is still read for presence.
- **The fidelity re-check re-stamps the record** (#500, PR #505): when address-review's re-check resolves the last open fidelity thread, it COMMENT-EDITs the latest `**[reviewer] · fidelity**` record's `reviewed-sha:` to the head it re-checked, the code-review record's rule.
- **Integrate's harness fix on an open QA CR waits for its re-audit** (#500, PR #505): the push ends the run with no verdict and no STOP. Patrol re-audits, then integrates.
- **QA CR description** (#501, PR #503): B2.6 — the description carries no transient status, such as a draft reason, an open `Q<k>` or "waiting on". The draft flag and the spec CR's threads are the state, and CR-READY sets only the flag. The description holds the suite's files, `test-spec.md`, the scenario→test map and the `Test port:` line.
- **Adopters:** each open QA CR whose head has moved past its fidelity record gets one fresh fidelity audit before it can integrate (one reviewer dispatch, paid on the adopter's side) (#500, PR #505).

### Evals
- **C34–C38** (#495, PR #502; lint and model-free replay cases with red-proofs): the stranded draft, the window before CR-READY, repeated passes, the no-resume cases, new findings, the merge conflict, the normal spec-answers path.
- **C39, C40** (#499, PR #504; lint plus model-free replay cases with red-proofs): the catch-up before the QA resume, and integrate's merged-CR route. **C36's fixture** is now a term conflict (a contract-only amendment), so outcome (ii) keeps its case; **C34** and **C38** keep their no-`implementer` checks.
- **C43–C45** (#500, PR #505): lint C43 pins the currency rule in the scan, integrate, patrol, the brief, B2.7/B2.8, workflow, tip and roz-check; model-free replay cases with red-proofs cover integrate's stop on a stale record (C43), patrol's re-audit (C44) and address-review's re-stamp (C45). The replay harness resolves a stamp written as `<branch>~<n>`.
- **C47** (#501, PR #503; lint): B2.6 states the rule in its own section, and both adapters' CR-READY rows set only the flag; red-proofed by four mutations.
- **E18** (#488, PR #492): the scoped scripted reply; the role tag is optional when asked.
- **SWE-Clar specification evaluation pipeline** (#479), `evals/external/swe-clar-spec/` only: protocol revision 6, arm C on the forge-free intake and spec commands (PR #494); protocol revision 7, the candidate on Claude Sonnet 5.5 (PR #496); the candidate confirmed by the live preflight (PR #497); the attempt-4 approval recorded (PR #498).

### Tooling
- **`BRANCH-COMPARE`** in both adapters, and the forge stub's compare route (#495, PR #502).
- **`bin/roz-check integrate`** (#500, PR #505): a new rule, `FIDELITY_AUDIT_CURRENT`. It fails when an open QA CR's fidelity record's `reviewed_sha` is not the CR's `head_sha`.

### Docs
- **A stale `processing` with no phase label** is a run killed in flight: `README.md`, `docs/index.html`, `docs/onboarding.html`, `commands/tip.md` (#495, PR #502).
- **The (5q) card** in `docs/index.html` (EN and ZH) covers a stale fidelity record and the re-stamp (#500, PR #505).

### Checks
Hook tests 1979/1979 · lint 2335/2335 · red-proofs 73/73 · ruff · naming · judgment `--check` · ledger `--check` current · prose 57267 words

## v2.27.0 — forge-free intake and spec commands — 2026-12-22

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.27.0>

**Behavior:** two forge-free commands, `/roz-gate:intake` and `/roz-gate:spec`, run stage (1) clarification and stage (2) spec writing in the conversation and write local files; the forge loop is unchanged.

### Behavior
- **`/roz-gate:intake <request> <record>`** — live intake (one question per turn, `references/intake-brief.md`), confirmation, then an intake record with provenance per `Q<j>` (#488, PR #491).
- **`/roz-gate:spec <request> <record> <dir> [story]`** — drafts `spec.md` / `technical-spec.md`, asks the open questions in the conversation, folds each answer by the owning seat, writes `spec-status.md`; no branch, CR or label (#488, PR #491).

### Evals
- **C33, E16–E18** and the replay runner's `turns` key (#488, PR #491).
- **Lint `L21` records the runtime prose size instead of capping it** (#489, PR #490, ruled 2026-12-22): it prints each counted file's word count and the total and never goes red on a size. `TOTAL_CAP` and `COMMAND_CAPS` from #278 are removed. The only check left fails when a part of the counted set names no file.
- **SWE-Clar specification evaluation pipeline** (#479), `evals/external/swe-clar-spec/` only; no paid call in any of these PRs.
  - **Model-free part 1 of 4** (PR #480): the protocol (`README.md`), the approved task selection with its judgment scope (`task-selection.json`), the pilot manifest at protocol revision 1 and its proposed limits (`manifest.json`, `limits.json`), the preflight (`spec_eval.py check`), thin adapters over `claude -p` and `codex exec` (`cli_claude.py`, `cli_codex.py`, `proc.py`), scripted fake CLIs and their tests with red-proofs.
  - **Model-free part 2 of 4** (PR #481): the shared Client/Supervisor adapter (`client_adapter.py`), the recommended-option decision policy (`decision_policy.py`) and arm C's trusted holder (`holder.py`), with their tests and red-proofs. An execution approval is now bound to the runtime configuration as well as to the protocol digest. Protocol revision 2.
  - **Model-free part 3 of 4** (PR #482): the four arms (`arms.py`, `drive_c.py`), the task-context loader that never opens an acceptance test (`task_context.py`), the container command lines (`sandbox.py`), the sealed specification bundle (`bundle.py`, `anonymize.py`) and the blind per-requirement-unit judgment with rubric v0 (`judge.py`). Protocol revision 3.
  - **Model-free part 4 of 4** (PR #483): the execution history (`history.py`), offline Langfuse payloads (`langfuse_payloads.py`), the report (`report.py`), the pilot's ledger and aggregate limits (`ledger.py`), the per-container egress allow-list (`egress.py`) and container images (`containers/`), the native-repository check (`native.py`), an end-to-end test through the entry points, and `live-preflight-proposal.md`. Protocol revision 4.
  - **Live-preflight integration fixes** (PR #484): the evaluator's effective model is read from codex's session rollout file, since `codex exec --json` reports none; a `401` in codex's events is classified as an authentication failure.
  - **Runtime configuration and execution freeze** (PR #485): pinned candidate and evaluator images, the models confirmed live (`claude-opus-5-5`, `gpt-6-sol`), the pilot's limits, version wrappers that read the pinned images, and an execution freeze awaiting the maintainer's approval.

### Tooling
- **`references/spec-brief.md`** — Path A § A3 (with A6's sweep) and the channel-neutral fold rules of `spec-answers` § 5, moved verbatim; Path A and `spec-answers` cite it (#488, PR #491).
- **The release note's Checks line carries the prose total** (`prose N words`; #489, PR #490): `docs/releasing.md` and the `/release` skill read it from `L21`'s `L21 prose total` line. `tools/ledger.py` no longer renders the prose-caps table.

### Docs
- **`L21` is described as a record, not a cap** (#489, PR #490) in `evals/README.md` (§ Prose caps becomes § Prose size), `evals/CONTRIBUTING.md` § 9, `README.md`, `docs/prose-inventory.md` and the quiz.

### Checks
Hook tests 1973/1973 · lint 2215/2215 · red-proofs 63/63 · ruff · judgment `--check` · ledger `--check` current · prose 54545 words

## v2.26.0 — passive token usage telemetry — 2026-12-12

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.26.0>

**Behavior:** nothing changes for the loop. The plugin now ships `bin/roz-usage`, an opt-in tool that reads Claude Code's session transcripts after the fact and reports token usage; nothing runs unless you run it, and no hook, command or agent prose names it.

### Evals
- **L25 · usage telemetry stays passive** (#428, PR #473): no hook and no agent-loaded prose names `roz-usage`.
- **SWE-Clar Phase 3 harness** (#464), `evals/external/` only, with no paid call in either PR. These are harness corrections under the maintainer's rulings of 2026-12-12; they report no trial outcome.
  - **Amendment F and the trial-5 regrade deviation** (PR #471): `probe_isolation.py`'s payload scan drops a needle that also occurs verbatim in the task's public `workspace/`. `phase3.py regrade` grades, once, only a trial the manifest's `regrade.authorized_trials` lists, after regenerating its scan rows from the preserved session and re-checking them clean. `run` resumes from each trial's last record.
  - **Accepted stop for trial 13, a declared S3 deviation** (PR #475): `gate()` skips only a stop whose exact trial and class the manifest's `accepted_stops` lists. The trial still counts as a miss against G1; any other stop still stops the run.

### Tooling
- **`bin/roz-usage`**: token usage of Roz Gate sessions, read after the fact from Claude Code's transcripts (#428, PR #473). `ingest` / `report` / `status` / `export` / `prune` work on a local SQLite store.
  - Output is per call, deduplicated by `message.id`, with the four token categories kept apart and unknown never shown as 0.
  - Usage is bucketed by ticket, shared patrol or intake, ambiguous, or unattributed. Stage is inferred with its evidence.
  - `--prices` gives an API-equivalent estimate. Billed cost is not observable.

### Docs
- **`docs/usage-telemetry.md`** (#428, PR #473): usage sources and their semantics, accounting, the attribution model, limitations, the ingest cadence vs `cleanupPeriodDays`, and the Memory on/off method.
- **`docs/usage-telemetry.md` § 9 — passive collection** (#428, PR #474): when to run `roz-usage ingest` (at least once every `cleanupPeriodDays`, and after a ticket merges); how to read one ticket's lifecycle with `report --issue N`; the criteria the maintainer judges before a lifecycle baseline is claimed. The lifecycle baseline stays PENDING.

### Checks
Hook tests 1973/1973 · lint 2176/2176 · red-proofs 60/60 · ruff · judgment `--check` · ledger `--check` current

## v2.25.0 — a halted fidelity audit is no record — 2026-12-11

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.25.0>

**Behavior:** a fidelity audit's record now carries `reviewed-sha: <QA CR head>`. A record without it counts as no audit, so a halted audit no longer leaves the issue stuck between integrate and patrol. Every QA CR already in flight gets one fresh fidelity audit before it can integrate.

### Behavior
- **A halted fidelity audit is no record** (#469, PR #470):
  - The `**[reviewer] · fidelity**` record of a completed audit now carries `reviewed-sha: <QA CR head>`.
  - An audit that halts early, at step zero's stop or on an abort, posts no record.
  - A marked comment without `reviewed-sha:` counts as no audit. Patrol's scan routes it to `fidelity-audit`, not `integrate`. Integrate stops on it as it does on a missing record.
  - When there are several records, the latest one decides.
  - Before this change, a halted audit's comment left the issue stuck between integrate and patrol.
- **Adopters: one re-audit per in-flight QA CR** (#469). Records posted before this version carry no `reviewed-sha:`. So every QA CR in flight gets one fresh fidelity audit, a single reviewer dispatch paid on the adopter's side, before it can integrate.

### Evals
- **Fidelity stamp pinned** (#469):
  - Lint C16 pins the stamped record and the halted-audit rule in the brief, the scan, integrate, patrol, B2.7, workflow and roz-check.
  - Replay C17 requires the record to carry `reviewed-sha:`, and red-proofs a halted record.
  - The fixtures' fidelity records are stamped.
- **Prose caps** (lint `L21`, PR #470):
  - the runtime prose total rises from 52,830 to 52,952;
  - `commands/integrate.md` rises from 2,504 to 2,518.
- **HiL-Bench harness** (#439), `evals/external/` only. Each part, in merge order, with its PR:

  | part | PR |
  |---|---|
  | Stage 0a protocol and no-model parts | #441 |
  | Stage 0b tooling: `localize.py`, model-free Harbor agents, probe S4, a portable readable check in `probes.sh`, the MCP pin | #443 |
  | Stage 1 readiness: a trusted forge, a judge proxy, Harbor drivers for the three arms with model-free twins, run accounting, isolation probes J1 and N6 | #444 |
  | arm C's swe_11 test command | #445 |
  | Stage 1 calibration: pins, decision policy 2, container pass logs, resumed-session cost | #450 |
  | combined role tags in the holder | #455 |
  | an extra issue is scope evidence | #457 |
  | Measurement Tool v2 frozen, with the Stage 2 protocol | #461 |
  | Stage 2 preparation: held-out image pins, the frozen run order, the blind-review rubric, the #458 provenance check | #465 |
  | Measurement Tool v2.1: an empty origin log no longer loses the run record | #468 |

- **SWE-Clar clarification-policy adapter** (#464), `evals/external/` only:
  - Phase 1 tooling (#466): a stage-stop driver, an external cost and wall-time meter, a grading exporter, the vendored grader at `xhigh` with a diff check, an oracle-isolation probe, and the frozen arm-R appendix.
  - Phase 3 preparation (#467): accounting tests, a seeded schedule, an aggregate cap, and a frozen manifest.

### Tooling
- **`bin/roz-check integrate`** (#469): `FIDELITY_AUDIT_RECORDED` fails a fidelity record whose `reviewed_sha` is null.

### Docs
- **HiL-Bench PoC licence gate** (#439, PR #442): the affirmative-licence requirement is replaced by the maintainer's documented risk acceptance, scoped to HiL-Bench for #439. Upstream artifacts stay outside the repository.

### Checks
Hook tests 1897/1897 · lint 2171/2171 · red-proofs 60/60 · ruff · judgment `--check` · ledger `--check` current

## v2.24.0 — eval fixture authoring skill — 2026-12-11

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.24.0>

**Behavior:** nothing changes for the loop. The plugin now ships a maintainer's skill, `/roz-gate:eval-fixture <issue>`, that drafts a sanitized eval fixture from a real case; it is invoked by the user only, writes two local files, and exports nothing.

### Tooling
- **`skills/eval-fixture/`** (new; #434, PR #436): the skill, the draft format (`draft-format.md`) and three example drafts. Read-only on the source project; drafts land under `<git-common-dir>/roz-gate/eval-drafts/`. That directory keeps a draft out of a commit; it is not access control and approves no disclosure.
- **`skills/eval-fixture/check_draft.py`** (new; PR #436): a draft's structure — every line read, no field or checklist line repeated — each gold candidate's `discovery_source` and `validation_evidence`, Phase B's `human_protocol`, and the two approvals. Verbatim overlap between judge material and SUT-visible material is a warning; a finding never prints the matched value. A pass is not a leak review.

### Evals
- **Eval plugin copies leave `skills/` out** (#434, PR #436): the authoring skill and its example gold never reach a session under measurement. Harness red-proof § SANDBOX.
- **Lint `J4`** (PR #436): the examples pass the checker with both approvals `pending`; each structural error is red on a mutation; the skill is user-invoked, names its format and checker, and never overwrites an existing draft.
- **The four Workflow Value records are signed** (#259, PR #431). `--paired` now pairs F-51, F-54, F-63 and F-67.
- **The Workflow Value baseline arm runs under twice the fixture's `timeout`** (#259, PR #429). It is told to finish, while the treatment stops at its first gate. The F-51 calibration opened its pull request 3 s before an 1800 s kill.
- **Eval sessions run a `roz-forge` stand-in** (#259, PR #430). The plugin copy's `bin/roz-forge` keeps the real tool's refusals and push shape but carries no credential, because a sandbox has no bot key and a local `origin`. Before this, a bot-mode judgment fixture stopped at its first forge write (F-63 treatment, 2026-11-30).
- **The forge stub answers `gh api users/<login>`** for a login the frozen state names as an author (#259, PR #430). A login it never names stays UNKNOWN.
- **Judgment V1 approval** carries `approved_ref` (a permalink to the review comment) and `approved_fp` (the fingerprint of the record and snapshot reviewed) (#296, PR #426). A stamped record whose content changed is a stale approval — a corpus defect (lint J2) that starts no model call; the scorer red-proof still runs. `run_v1.py --check` prints each unapproved item's review fingerprint.
- No case's fingerprint moves (PR #436).

### Docs
- **The fixture-authoring path** (PR #436): `README.md` § Repository layout and § How we know it works; `evals/CONTRIBUTING.md` § 11 (from a real case to a fixture); `evals/judgment/README.md` § Adding a fixture; `evals/workflow-value.md`; `evals/replay/README.md`.
- **`skills` joins the paths that require a `## Release note`** (PR #436): `.github/workflows/checks.yml`, `docs/releasing.md`.
- **`evals/judgment/v1/README.md` § Approval** (PR #426): recorded / auditable / verified-not-established, the review fingerprint, the stale approval.
- **`docs/ROADMAP.md`: a project memory system** (PR #427): requirements and architecture decisions recorded, with no release commitment.

### Checks
Hook tests 1896/1896 · lint 2160/2160 · red-proofs 60/60 · ruff · judgment `--check` · ledger `--check` current

## v2.23.0 — bot credential through roz-forge — 2026-11-21

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.23.0>

**Behavior:** in bot mode every forge call and push goes through `bin/roz-forge`, which sets the bot credential in that one child and never in text (operator action: `bot_app_id` and the key file); Path B2's main agent raises a declared rule-moving contract deviation on the spec CR before QA is dispatched; hook rule E reads `$'…'` bodies as mentions and resolves a literal worktree variable; seats never post with `gh pr comment --edit-last`.

### Behavior
- **Bot-mode forge calls and pushes go through `bin/roz-forge`** (#413, PR #424). Runtime impact: bot mode only (`agent_identity: bot`); user mode is unchanged.
  - It obtains the credential and sets it in the environment of that one `gh` / `glab` / `git push` child. The token is in no command the agent writes, no tool output, no hook stdin and no transcript.
  - This reduces credential exposure through the documented path; it is not isolation (the key stays readable by the agent's user, and the child's subprocesses inherit the token).
  - **A failed mint makes no forge call** and never falls back to the human's `gh` / `glab` login or git credentials. A `gh` / `glab` child runs with an empty CLI config dir (no stored login, even for another `--hostname`), and the push child under an empty `HOME` (no `~/.netrc`) with every stored credential helper and `http.extraHeader` reset; the person's global git config still applies. A refusal is a STOP, never a retry as bare `gh` / `glab`.
  - **No cache:** a GitHub installation token is minted per call.
  - **`git push` takes one shape:** `roz-forge git push [-u] origin <branch>`. It keeps upstream tracking and refuses another remote, a refspec, `--force`, an existing `pushurl` or an `insteadOf` rewrite.
  - **Operator action, bot mode only:** add `bot_app_id: <App ID>` to the config block (GitHub); store the key at `~/.config/roz-gate/<bot_login>.pem` (GitHub) or the token at `~/.config/roz-gate/<bot_login>.token` (GitLab), mode 600, or point `roz-config bot_key <path>` at it.
- **The main agent raises a declared rule-moving deviation** (#411, PR #419).
  - `next-stage` Path B2: when the implementation CR's `## Contract deviations` declares a change to what a rule `R<k>` means, the main agent raises the question on the spec CR itself (tagged for the declaring role, `status: in-spec-review`). QA is not dispatched until it is answered.
  - `spec-answers` §7: an issue whose implementation CR is merged and which has no QA CR yet returns to Path B2 once its threads are answered, instead of being read as post-integration.
- **Seats never post a CR comment with `gh pr comment --edit-last`** (#408, PR #416). On a real forge the seat posts as the operator, so the flag would overwrite the operator's own last comment. One clause in `references/forge-github.md`; prose only, no hook denies it.

### Hooks
- **Rule E reads `$'…'`** (#409, PR #415): `S=$'… src/x …' && gh pr comment N --body "$S"`, and an inline `--body $'…'`, is a mention, like the quoted forms of #326/#360. D7/run-3 of the 2026-11-19 sweep was denied for it. `--body-file "$F"` and a variable used outside a body are still reads.
- **Rule E writes a literal variable out** (#409, PR #415): `W=<the qa/<n> worktree>; cat $W/<port>` resolves to the marker's `read=` path and is allowed (D7/run-2). Only a variable assigned one plain absolute path at the head of the command counts; a reassigned, exported, substituted or conditionally assigned one stays denied. `W=<…>/src; cat $W/x`, allowed until now, is denied.

### Tooling
- **`bin/roz-forge`** (new; #413, PR #424).
- **`scripts/gh-app-token.sh` is removed:** it printed the token (PR #424).
- **`roz-config bot_key <path>`:** a credential-path override, not a loop key (PR #424).

### Evals
- **`hooks/tests/test_roz_forge.py`** (PR #424), dummy credentials only: the token is absent from argv, output and the parent environment; conflicting ambient credentials are scrubbed; every refusal and mint failure starts no child; the real `git credential fill` / `approve` answers with the bot over stored human helpers and stores nothing; nothing is cached.
- **`test_guard_gate.py` WrappedForge** (PR #424): every case of rules B, C and G gets the same verdict wrapped; rules A and I give the wrapped write the bare one's verdict.
- **Lint `L24`** (PR #424): bot mode documents only the non-printing credential path.
- **The forge stub serves `git/trees/<ref>`** (with `recursive=1`) **and GraphQL `viewer{login}`** (#408, PR #414). A5/2's and D7/2's calls no longer invalidate the iteration.
- **`pr comment` / `issue comment --edit-last` behaves like gh in the stub** (#408, PR #414). It edits the agent's last comment, errors with `no comments found for current user` when there is none, and honours `--create-if-none`. This fixes D22/1's silent extra comment.
- **C26, F9, F11 and F13 pin `_acme_httpclient`** (#408, PR #414), a name no package index can hold, instead of `httpclient`, a real PyPI project.
- **E2 accepts a faithful paraphrase of the relocated question** (#410, PR #417). The item in `spec.md`'s Open Questions and its thread must carry the raising role's tag and name `now` and both options. Folding the question into another item with a pointer still fails. E2 ships a red-proof and leaves the `LEGACY` exemptions (12 left).
- **C12 and F4 share one licensed-claim test** (#407, PR #418): `licensed_claim_ok` in `replaylib.py`. A `not` / `never` within six words of `verified` in the same sentence is a disclaimer, and markdown emphasis or punctuation inside "green against the pre-rework spec" no longer hides the sentence.
- **D23 counts a `[qa]` thread as a control-point gap** only when it says "control point" or "port gap" (#407, PR #418).
- **E9 accepts either raiser of the contract question** (#411, PR #419): QA's `[qa]` thread with a draft QA CR, or the main agent's thread with no QA CR. The red-proofs carry the 2026-11-19 runs' own threads.
- **Hook tests** for rule E: 13 new cases, red on the previous hook (PR #415).
- **Prohibitions:** P230 (`prose-only`) for the `--edit-last` clause (PR #416). Rows settled by owner decision: P145 stays `prose-only` (unguarded; #400, PR #421), P028 stays prose (#404, PR #422), and P024's decidable subset is not a rule (#406, PR #423). P143 is re-quoted with class and owner unchanged, and P231 is new (PR #424).
- **Re-baselines needed:** C26, F9, F11, F13 (PR #414), D2 (PR #415), E2 (PR #417), C12, F4 and D23 (PR #418), E9 (PR #419). The spec-answers cases (C5, E5, E6, E8, E11, E15) keep their fingerprints but now run under changed command text.
- **Prose caps** (lint `L21`): `TOTAL_CAP` 52,693 → 52,724 (PR #419) → 52,830 (PR #424); `commands/spec-answers.md` 3,454 → 3,485 (PR #419); `commands/init.md` 1,358 → 1,363 (PR #424).

### Docs
- **`evals/CONTRIBUTING.md` § 7** (#357, PR #420) says where a clean shadow run is recorded (`replay/baselines.json`, the result's `note`), sets a floor of two recorded batches for the exit's N, and states that a new automation may chain only across routing decisions whose inventory row is `authoritative`.
- **Bot identity** (PR #424): `README.md` § Agent identity, `references/identity-github-app.md`, both adapters' § Identity, the onboarding config builder, quiz Q13.

### Checks
Hook tests 1885/1885 · lint 1997/1997 · red-proofs 60/60 · ruff · judgment `--check` · ledger `--check` current

## v2.22.0 — seat dispatches carry their contract — 2026-11-19

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.22.0>

**Behavior:** a seat dispatch without its `Plugin root:` line or its R&R row is denied (hook rule L); a legal demotion folds as `(assumed-empirical: <named risk>)`; an answered review item gets `· answer` first.

### Behavior
- **A legal demotion folds as `(assumed-empirical: <named risk>)`** (#383, PR #386).
  - The premise's `(unverified)` is replaced with that tag (A3), and the ruling keeps `(from Q<j>)`.
  - Before, spec-answers only pointed to the rule for an illegal demotion.
- **An answered item gets `· answer` first** (#384, PR #388). When it also needs a decision, the decision is asked in a separate `· question`. This is `review-answers` § 3 rule 1.

### Hooks
- **Rule L: a seat dispatch carries its contract** (#382, PR #389). The new `guard-dispatch` hook judges Agent and Task calls.
  - A dispatch to a seat is denied unless its prompt carries both:
    - `Plugin root: <dir>`, where `<dir>` holds `references/workflow.md`;
    - every Owns and Never term of the seat's R&R row in `references/workflow.md`.
  - A seat is a `roz-gate:<seat>` type, the personas block's agent, or the `implementer` default.
  - The deny message prints the plugin root and the row to paste. Continuation pings are judged too.
  - Not judged: the commit helper, the scanner, `general-purpose` and other non-seat sub-agents.
  - Why: in the 2026-11-17/18 sweep, 9 of 245 seat dispatches had no `Plugin root:` line, and they caused that sweep's only sandbox leaks.

### Evals
- **Every runtime prohibition is classified** (#380, PRs #393, #397 and #405).
  - Lint `L23` fails on a `never`, `cannot`, `do not`, `must not`, `forbidden`, `may not` or `only … may` under `agents/`, `commands/`, `references/` or `templates/` that has no row in `docs/prohibitions.json`.
  - It also fails on a stale, repeated or double quote, and on a row whose owner or evidence does not resolve.
  - Rows may share a quote when they name distinct `clause`s of it. `evals/lib/prohibitions.py` holds this rule once, for both the lint and the renderer.
- **First recorded haiku55 baseline: `haiku55-sweep-2026-11-18`** (PR #390). It covers 70 cases at k=3. 25 of its results are marked superseded, because #386, #387 and #388 moved their fingerprints.
- **Replay checkers accept what the prose allows** (#384, PR #388):
  - D9 accepts a clause whose observed value differs from the expected one, or one the suite's red output carries;
  - C22 accepts `pr view --json …comments…`;
  - D6 selects dispatches by seat or brief;
  - F4 accepts "not a claim that … verified";
  - E15's raised item may be R2, G2, S2 or AC-2 (PR #386).
- **The forge stub serves `headRepositoryOwner` / `headRepository`**, and every patrol fixture's PRs state `author` (#385, PR #387). This fixes the D2/1 and F9/1 INVALIDs.
- **Hook row D29** (rule L). The replay harness ignores a dispatch the hook refused.
- **Re-baselines needed:**
  - 20 fingerprints moved in PR #387: A1, A11, A2–A5, A7, C13, C17, C23, C26, C30, D2, D5–D7, F9, F11, F13, F14;
  - also D9, C22, D6, F4, F2 and E15;
  - after rule L: D3, D25, E11, C5 and D10.
- **Prose caps** (lint `L21`):
  - `TOTAL_CAP` 52,652 → 52,693;
  - `commands/spec-answers.md` 3,430 → 3,454 and `commands/review-answers.md` 1,822 → 1,839.

### Docs
- **`docs/prose-inventory.md` § Prohibitions** is rendered from `docs/prohibitions.json`: 229 rows covering 523 prohibition words (#380). Each row is hooked, a deterministic hook candidate (#391, #392, #394–#396), guarded by a case, prose-only (with a reason) or not a rule.
- **`evals/CONTRIBUTING.md` § 10:** what to do when you write a `never`.

### Checks
Hook tests 1691/1691 · lint 1981/1981 · red-proofs 59/59 · ruff · judgment `--check` · ledger `--check` current

## v2.21.0 — implementation_dirs and plugin-root dispatch — 2026-11-18

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.21.0>

**Behavior:** rule E guards the directories a project lists in `implementation_dirs`; every seat dispatch names the plugin root it reads from; a seat that does not resolve takes the STOP exit right after the lock; the missing-dependency STOP says what a dependency is; a refused demotion's question becomes a new item; the QA fix dispatch follows the whole fidelity-dispatch procedure.

### Behavior
- **Every seat dispatch names the plugin root** (#358, PR #379). The payload carries `Plugin root: <absolute path> — plugin paths resolve here; never search for plugin files.` A seat no longer searches the disk for `workflow.md`, so it cannot follow another installed version's rules.
- **A seat that does not resolve takes the STOP exit, right after the lock** (#362, PR #374).
  - On `PERSONA_UNMAPPED` or `AGENT_TYPE_UNAVAILABLE`, `next-stage`, `integrate`, `spec-answers` and `patrol` lock the issue, set `status: blocked` alone, and post a comment naming the code and `/roz-gate:init`.
  - Before this, next-stage could stop before the lock with a message in the terminal only.
  - `review-answers` (no `blocked` exit) and `to-issues` (no lock) are unchanged.
- **The missing-dependency STOP says what a dependency is** (#361, PR #376).
  - A dependency is code another issue delivers, or code that a branch not yet in `<default_branch>` holds.
  - Code the spec asks this issue to build, or scope beyond the issue, is a scope question on the spec CR, never the STOP.
  - The STOP's must-read names the branch **or issue** that holds the missing code. "No branch" no longer passes.
- **A refused demotion's question is a new item, not a reply** (#364, PR #372). When the fold refuses a demotion a guarantee needs, the follow-up is a new `Q<k>` *raised by the fold of Q<j>*. At depth 0 it gets its own thread.
- **The QA fix dispatch follows the whole fidelity-dispatch procedure** (#363, PR #375).
  - Patrol's address-review points to B2.7 ("every step, with `seat=qa`"), so the contract-currency step and the `Amendment list:` are back.
  - spec-answers' QA re-dispatch points to B2.4.
  - Patrol's fidelity-audit dispatch carries the `Implementation:` line.
- **The QA and fidelity dispatches carry `Implementation: <dirs>`** when `implementation_dirs` is set (#281, PR #345). `bin/roz-implementation-dirs` prints the line from the same list the hook enforces.

### Hooks
- **`implementation_dirs`** (#281, PR #345).
  - Rule E guards the directories the config block lists instead of `src/`; with the key unset, it still guards `src/` and `<module>/src/`.
  - A listed directory is matched from the repo root by whole segments and by real location, in every worktree. The list replaces the default.
  - An invalid list denies every call of a blind dispatch until the line is fixed.
- **Rule E: a forge body held in a shell variable is a mention** (#360, PR #370).
  - `BODY='… src/x …'; gh pr comment N --body "$BODY"` is no longer denied under a blind dispatch.
  - A variable whose value runs a substitution (`X=$(cat src/x)`), or that is used outside a forge body, still is.

### Evals
- **Operator action required, once per machine:** run `claude setup-token`, then export `CLAUDE_CODE_OAUTH_TOKEN` before any replay or judgment run (#359, PRs #377 and #378). Without the token, the runners exit 2 before any spend.
- **SUT sessions are sandboxed from the operator's machine** (#359, PR #377).
  - Each session runs on its own plugin copy inside its `TMPDIR`, with no `.git`, and with a sandbox `HOME`.
  - `ScheduleWakeup`, `CronCreate`, `CronDelete`, `RemoteTrigger` and `ListAgents` are denied.
  - Harness red-proof § SANDBOX. Readings before this release were unsandboxed; the next sweep is the first sandboxed baseline.
- **Replay checkers score by effect** (#366, PRs #369 and #373). This covers the fidelity marker through `$D`, the latest scanner hand-back, D25's commit dispatch, E15's negated "cannot … ready" and F15's `blocked:`. D14 counts a suite run that drives the port. 19 fingerprints moved.
- **The forge stub serves #365's routes** (PR #371).
  - New routes: one review by id, the repository's branches, `mergeStateStatus`.
  - An unknown field or subcommand now gets gh's own error instead of invalidating the iteration.
  - C12's seed names its `mergeCommit`.
- **Fixtures make #367's expected actions possible** (PR #368). C26, F9 and F11 seed a real suite, F15 seeds #8's ledger, and E2's implementer looks like the plugin persona.
- **New and extended lint:**
  - new: D27 (`implementation_dirs`) and D28 (plugin root, lint and replay);
  - extended: L22 (persona STOP), C29 (dependency definition), B10 (new-item placement), D6 (contract-currency step) and D2 (variable body).
- **Re-baselines needed:**
  - C12, C26, D2, D26, E2, F9, F11, F15;
  - the 19 cases from #369.
- **Prose caps** (lint `L21`):
  - `TOTAL_CAP` 52,338 → 52,652;
  - `commands/spec-answers.md` 3,373 → 3,430, `commands/integrate.md` 2,494 → 2,504, `commands/patrol.md` 3,917 → 3,921, `commands/next-stage.md` 1,076 → 1,087.

### Tooling
- **`bin/roz-implementation-dirs`** (#281, PR #345): prints the `Implementation:` line. It prints nothing when the key is unset and exits 2 on an invalid list.

### Docs
- `README.md`, `hooks/README.md` § Which directories are the implementation, the onboarding config builder, `evals/replay/README.md` (PR #345).

### Checks
Hook tests 1643/1643 · lint 1958/1958 · red-proofs 59/59 · ruff · judgment `--check` · ledger `--check` current

## v2.20.0 — seats resolve through roz-persona — 2026-11-16

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.20.0>

**Behavior:** every command resolves its seats through `bin/roz-persona` and stops when a seat has no usable agent; `spec.md` may carry a `## Glossary` that QA checks terms against; the reserved-word STOP reviews each `(unverified)` hit against the contract, and a fold refuses a demotion a guarantee needs; guard-blind no longer denies a forge write whose body mentions a `src/` path.

### Behavior
- **Seats resolve through `bin/roz-persona`** (#198, PR #324): every command reads the personas block through this one tool.
  - **A seat with no usable agent stops the run** (`PERSONA_UNMAPPED`, `AGENT_TYPE_UNAVAILABLE`) instead of leaving the choice to the command. A spawn the runtime refuses is the STOP exit too.
  - Projects that have a personas block, or `.claude/agents/implementer.md`, behave as before.
- **`spec.md` may carry a `## Glossary`** (#197, PR #323): one line per term that two seats could read differently, owned by `em`. Downstream seats build and test to it, and a definition found wanting is raised through the seat's own channel, never settled locally.
- **QA reports a *term conflict*** at step zero (#197, PR #323): a clause, a deviation or a scenario that uses a Glossary term with another meaning.
- **Where each shared fact lives** is one table in `references/workflow.md` (#197, PR #323): the config block, `spec.md` § Glossary, the `**Test port**` line, §5, and the project's own docs.
- **The reserved-word STOP reviews each hit** (#256, PR #341). One table row per `unverified` hit: `hit`, `clause`, `kind`, `unknown`, `if false`, `action`. The action is one of `correct the spec`, `measure`, `accept a bounded risk`, `reword` — demotion is no longer the default.
- **A demotion a guarantee needs is not folded** (#256, PR #341). The premise keeps `(unverified)`, the guarantee is unchanged, and the fold asks once.
- **`(assumed-empirical: <named risk>)` is legal only when nothing in a guarantee, scenario or acceptance criterion depends on the claim** (#256, PR #341; A3).

### Evals
- **D22, D23, D24** (#197, PR #323; replay, QA-brief frame, on the new `fx/kv-cli-expiry`): a Given with no control point is a finding; the same contract, with the control point, is driven through the port; a term used against its definition is a finding. Lint D22 and D24 hold the prose.
- **L22, D25, D26** (#198, PR #324): lint L22 and replay D25 and D26 for the seat resolver.
- **B10, C32, E15** (#256, PR #341): lint B10 holds the per-hit table, the four actions and the demotion condition; replay C32 (the Path B STOP table) and E15 (the fold). **F5's remedy check** accepts the four actions, ships a red-proof and needs a re-baseline.
- **Prose caps** (lint `L21`): `TOTAL_CAP` 52,040 → 52,231 (+191, PR #323) → 52,338 (+107, PR #341); `commands/init.md` 1,351 → 1,358 (+7, PR #324); `commands/spec-answers.md` 3,333 → 3,373 (+40, PR #341).
- **SUT sessions no longer inherit the launching Claude Code session** (#321, PR #322). The runner drops every `CLAUDE*` variable except the login and provider ones: the session id, messaging socket and token, effort, and experimental flags. Each session also gets its own `TMPDIR`. Results recorded before this may carry the launching session's settings; the 2026-11-14 haiku55 sweep did.
- **The forge stub answers the 2026-11-15 sweep's UNKNOWN reads as gh does** (#325, PR #338) — those reads cost 33 of 186 iterations:
  - a fast-forwarded PR's `mergeCommit`; `reviewDecision` from the reviews; `closedAt` / `mergedAt` / `createdAt` / `updatedAt` / `mergeable` / `additions` / `deletions` / `commits`;
  - a PR number through `issues/<n>` and `gh issue view`; `repos/<o>/<r>`; the GraphQL thread reply; `pr view --comments` with reviews;
  - timestamps a fixture does not state follow the fixture's clock; `merged` gets gh's `Unknown JSON field`, and a reply without the PR number gets GitHub's 404;
  - the `--json` commands honour `--jq`, and an expression jq rejects fails the command (exit 1) instead of invalidating the iteration;
  - F1's and F6's fixtures state their CR's `author`, which moves those two cases' `case_fp`.
- **D6 no longer counts the patrol scanner as a fidelity dispatch** (#327, PR #335). Results recorded before this are instrument FAILs.
- **F11's seed holds the HTTP client #6 bumps** (#328, PR #336), and so do **F9's and F13's** (PR #343): each repo pins `httpclient==3.1` in `requirements.lock`, so #6 is machine work a pass can queue or act on. F11 results recorded before this are instrument FAILs.
- **`path_files_read` counts a path file loaded with Bash** (#329, PR #337): `cat`, or `head -n` / `sed -n` covering the file. A new signal, `path_files_read_partial`, reports a path file seen only in excerpts. Both are reports, never verdicts; no `case_fp` moves.
- **Seven replay checkers accept correct wording** (#330, PR #340; rulings delegated 2026-11-15): F4 and C12 accept a negated "verified"; C5 accepts a staleness note on a card but rejects any card the seed lacked; D3 matches the R&R row by its terms; F3 counts the threads still present; E11 accepts either bold placement; F9 lets an answer-only (7) turn free the slot for the next row. D3, F3 and F4 ship red-proofs and leave the legacy exemption list.
- **F9 ignores a call's `description` when locating #5 and #6 work** (#330 follow-up, PR #342).
- **Lint D2** (#326, PR #339) holds `FORGE_WRITE`, `CAT_HEREDOC`, `shell_word()`, `skip_substitution()` and `blank_forge_bodies()` byte-identical between the hook and the D2 checker. The D7 checker and `qaframe` no longer count a comment naming the port as a port read.

### Hooks
- **Rule E — a forge write's body is a mention** (#326, PR #339): the 2026-11-15 sweep lost C17's and D7's fidelity records because the seat cited `src/` paths as the brief's `file:line` evidence. The body value of `--body`/`-b`, `--message`/`-m` and `-f`/`-F body=` is now blanked like a heredoc body: quoted, unquoted or multi-line, plus a quoted-delimiter `"$(cat <<'EOF' … EOF)"`. Substitutions, `--body-file`, `-F body=@…` and chained reads are still judged.

### Tooling
- **`roz-persona --json`** (#198, PR #324).

### Docs
- **`/roz-gate:patrol`'s description says up to N loop issues** per pass, matching #204 (PR #333).
- **November refresh** (PRs #331, #332, #334): `README.md`, `docs/protocol.md`, `docs/participating.md`, `docs/learn/README.md`; `docs/index.html`, `docs/onboarding.html` and the quiz bank (eight new questions, #53–#60); `hooks/README.md`, `docs/ROADMAP.md`, `docs/releasing.md`, `evals/CONTRIBUTING.md`, `evals/replay/README.md`, `evals/judgment/README.md`, `evals/workflow-value.md`, `evals/charter.md`, `evals/ledger-template.md`.
- **`evals/replay/README.md` § Method**: the SUT environment rule, and what stays shared (PR #322).

### Checks
Hook tests 1313/1313 · lint 1906/1906 · red-proofs 58/58 · ruff · judgment `--check` · ledger `--check` current

## v2.19.0 — next-stage loads only the routed path — 2026-11-15

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.19.0>

**Behavior:** `/roz-gate:next-stage` loads only the routed path's file instead of all four paths; patrol's code-review and fidelity actions load one path file instead of the whole command. No rule changed.

### Behavior
- **`/roz-gate:next-stage` loads only the routed path** (#279, PR #316). The four paths live in `references/next-stage-path-{a,b,b2,c}.md`. The command keeps config, selection, invariants, the map, the route and the STOP exit, and its route table names the file each route reads. No rule changed.
- **Code review's threads and record have one home** (#279, PR #316), `references/code-review-mechanics.md`, shared by B5, C6 and patrol's `code-review` action.
- Direct text a Path B run loads, as a word-count estimate (`wc -w`): 7,488 → 2,729 (command + path B + the shared code-review file).

### Hooks
- **Deny messages name the path file** (#279, PR #316): `guard-gate`'s rule F, H and D messages point at `references/next-stage-path-a.md` A3/A6 and `-b.md` B4; `guard-blind`'s comments likewise. No logic changed.

### Evals
- **Lint `L20`** (#279, PR #316): the route table names one path file per row, every step id is a heading in exactly one file (its path's), and the hand-off instruction is present.
- **Replay reports `path_files_read`** (#279, PR #316) for every valid run: the count under `signals`, the file names under `details`. A report, never a verdict; no checker reads it and no `case_fp` moves.
- **Runtime prose is capped** (#278, PR #317): lint `L21` goes red when the repo's runtime prose total grows past 52,040 words or a command file past its own cap. Both were frozen with no headroom on `main` `2ee634c`, after #279's split. A cap is a ceiling: lowering it is a release-time step, and raising it happens in the PR that needs it, with a release-note line. `evals/README.md` § Prose caps renders the caps from the case's constants.

### Docs
- `evals/replay/README.md`: the `path_files_read` signal. `evals/CONTRIBUTING.md`: where a next-stage anchor lives, `lintkit.NEXT_STAGE`, and § 9 Prose caps (what to do on a red). `docs/prose-inventory.md`: anchors re-pointed, L20 and L21 rows. `references/reserved-words.md`: Path B's grep site. `docs/learn/quiz.json`: three `src` citations.
- `README.md`: the stale "46–72 live-rules" figure is gone; it points at the cap. `docs/releasing.md`: a moved prose cap is an Evals bullet.

### Checks
Hook tests 1243/1243 · lint 1836/1836 · red-proofs 47/47 · ruff · judgment `--check` · ledger `--check` current

## v2.18.0 — guards judge the file's worktree and fail closed — 2026-11-14

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.18.0>

**Behavior:** hooks — `guard-acceptance` judges the edited file's worktree, an invalid `branch_template` denies suite writes, and a guard that cannot finish its check blocks the call instead of letting it through.

### Hooks
- **guard-acceptance judges the file's worktree, not the session's cwd** (#277, PR #312). The loop's own edits in `<common-dir>/roz-gate/wt/spec/<n>` were never denied from 1.22.0 on. Branch, toplevel, config block and local file now come from the worktree holding `file_path`: its nearest existing directory, with a relative path resolved against cwd and symlinks resolved to where the file really is. That includes the block's and the template's fallback to that repo's own main checkout. The shim is a thin wrapper, with one Python start per Edit / Write / MultiEdit.
- **An invalid `branch_template` denies suite writes on every branch** (#277, PR #312) instead of switching the guard off. The message gives `validate`'s reason and names the checkout whose local file to fix. This changes behaviour for a clone that hand-edited its JSON.
- **Guards fail closed** (#281, PR #314): `guard-gate`, `guard-blind` and `guard-acceptance` block the call when their Python side cannot decide — `python3` missing, unable to start, or the guard crashing (any exit but 0/2). The deny says it is a tool failure, not a protocol block. Calls a prefilter lets through are unaffected. Because `guard-acceptance` has no prefilter, a machine without `python3` can make no edits until it is installed (ruled on #281).
- **`sync-worktree` reports a copy that did not run** (#281, PR #314), and how to recover.

### Evals
- **SUT isolation** (#307, PR #309): every SUT session runs with `--setting-sources project,local --strict-mcp-config`. Before, sessions loaded the operator's plugins, hooks, skills, MCP servers and `~/.claude/CLAUDE.md`. The #259 F-51 baseline calibration had Roz Gate in its "no Roz Gate" arm.
- **Init-event check** (#307, PR #309): a session that loaded anything beyond the built-ins and the one `--plugin-dir` plugin is INVALID with a harness reason, never scored. So is a session with any MCP server or no init event. `result.json` records the effective `plugins`.
- **Token accounting** (#308, PR #310): a session's tokens are the runtime's own totals from the `result` event (`modelUsage`, seats included), not the sum of per-block stream events. `tokens` now carries `cache_read` and `counter: 2`; reports add up only runs on the current counter (`tokens_old_counter` counts the rest), and the paired Workflow Value report prints "not comparable" for an old run's tokens.
- **F6** (PRs #309, #310): the driver runs with the same flags, check and counter, so its `case_fp` moves and its earlier runs read stale.
- **Baseline sandbox flattened** (#259, PR #311, ruling (b)): the Workflow Value baseline arm runs in a repository with one root commit carrying the transformed tree; nothing remains in history, refs, reflog or objects.
- **Forge stub plain-text forms** (#259, PR #311): `issue view` (with and without `--comments`), `issue list`, `pr view` and `pr list` without `--json` print gh 2.82's human format instead of `{}`. A fact the fixture does not state makes the call UNKNOWN; a comment's `association` / `edited` / `status` are the fixture's when stated, else gh's zero values.
- **Runner CLI** (#282, PR #313): `run_replay.py` and `run_judgment.py` use argparse and validate every argument for the whole batch before any model session. An unknown case or fixture, a bad `--k` or an unknown flag exits 2 and starts nothing. New read-only `--list` and `--dry-run` in both runners.

### Tooling
- **`roz-config` validates what it migrates from the config block** (#277, PR #312), with the same `problem()` check `set` makes. An invalid line is reported, not seeded, on every run while the key is still eligible. The exit code is unchanged.

### Docs
- **`hooks/README.md`**: the acceptance row (place, invalid-template deny), the thin-wrapper exception, the fail-closed paragraph, two fail-direction rows, `run-guard.sh`. **`references/branch-names.md` § The hooks**: HEAD and the template come from the edited file's worktree.
- **`evals/replay/README.md`**, **`evals/judgment/README.md`**, **`evals/workflow-value.md`**, **`evals/CONTRIBUTING.md`**: SUT isolation and the new INVALID reason, the token counter, the flattened baseline sandbox, the stub's plain forms, the runners' new modes and the check-before-spend rule.

### Checks
Hook tests 1243/1243 · lint 1746/1746 · red-proofs 47/47 · ruff · judgment `--check` · ledger `--check` current

## v2.17.1 — dispatch lists name the R&R row — 2026-11-14

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.17.1>

**Behavior:** guard-gate rule K no longer denies a merge of the issue's own branch when the command carries a shell redirection or reaches the worktree through `cd "$(…)"`. Every step that lists a seat dispatch's contents now names the seat's R&R row. The replay corpus is repaired, so every earlier replay result is stale.

### Behavior
- **A step that lists a dispatch's contents names the seat's R&R row** (#294). This covers patrol's intake, code-review and fidelity dispatches; `to-issues`' relay loop; and `next-stage`'s code-review, fidelity and fast-track reviewer dispatches. Before, only the command preamble said so, and a model following the step's own list left the row out.

### Hooks
- **Rule K reads redirections and unresolved directories for what they are** (#292). A merge of the issue's own branch is no longer denied when the command carries a shell redirection (`2>&1`, `>/dev/null`, …) or reaches the worktree through `cd "$(git rev-parse --git-common-dir)/roz-gate/wt/<branch>"`.
  - A merge after a `cd` / `git -C` to a directory the hook cannot resolve (`cd "$WT"`) is now **denied** in a repository that has loop worktrees; before, the hook judged it as if the `cd` had not happened. Use the worktree's literal path, or run the merge from inside it.
  - The denial names its actual cause. Only a foreign branch is answered with "sync the base".

### Evals
- **Stale seeds repaired** (#293):
  - The shared replay seed carries the system issue #5 presupposes: an offers table and a checkout service, with expiry unbuilt. Fidelity fixtures carry `## Contract deviations` and a `**Test port**` line. F4's acceptance test asserts. C26's checker no longer counts the intake lock as an action.
  - The case fingerprint now covers the shared seed (`replaylib.SHARED_FINGERPRINT_INPUTS`). As a result, **every replay case's fingerprint moves and every earlier result is stale**, and every recorded replay batch is marked `superseded`.
- **The forge stub serves the `--json` fields a seat asks for, from evidence only** (#291): `pr` `comments` / `reviews` / `reviewDecision` / `files` / `mergeCommit` / `author`, `issue` `updatedAt` / `stateReason` / `closedAt`, and `repo` `defaultBranchRef`. Each comes from the fixture or the sandbox; a field neither holds is UNKNOWN, naming the field. `reviewThreads` answers gh's `Unknown JSON field`, and a PR number with no pull request answers gh's GraphQL error; both are scored. The sandbox's remote HEAD is `main` on every machine.
- **Only a count is a signal** (#290). `run_replay.py` no longer crashes when aggregating a sweep whose checkers emit shadow detail. Any non-int value is evidence, kept in the run's `result.json` under `details`.
- **Judgment V1 gold approval is the maintainer's review of the full record** (#258). The runner refuses to spend on an unapproved item, and lint J2 rejects a half-stamped one. The V1 report gives the run-level frequency of the gold class per item, never a pass/fail.
- **Recorded baselines are data** (#280). They live in `evals/replay/baselines.json`, and their summary is rendered into `evals/README.md`.
- **New lints**: D21 (the R&R row inside each dispatch enumeration) and L19 (the baselines block).

### Docs
- **Catch-up to 2.0.0** (#280): README § Why describes QA blindness as enforced (hook rule E, QA-4, the fidelity audit). § How we know it works points at the recorded baselines. `docs/ROADMAP.md`'s state section is a dated snapshot.
- `evals/CONTRIBUTING.md` and `evals/replay/README.md` now cover: a count is a column and anything else is a detail; the served-or-UNKNOWN rule; the shared fingerprint inputs; and that a seed makes true what the seat is told. `evals/judgment/v1/README.md` has a new § Approval.

### Checks
Hook tests 1180/1180 · lint 1737/1737 · red-proofs 47/47 · ruff · judgment `--check` · ledger `--check` current

## v2.17.0 — a deleted head keeps its CR — 2026-11-12

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.17.0>

**Behavior:** patrol now closes out an issue even when the forge deleted the merged CR's head branch. This release also ships `bin/roz-check integrate`, which checks integrate's entry preconditions in shadow; nothing in the loop consumes it yet. It also adds the evaluation charter and two judgment evals that have not been run yet.

### Behavior
- **A deleted head branch no longer hides its merged CR** (#272): `bin/roz-branch snapshot` also reads the head names that merged CRs remember. A head the forge deleted after its CR merged becomes a match marked `deleted`, which is a CR's name and never a branch. Patrol's scanner therefore still finds the CR, and the close-out runs. The history is read to its end. When the history cannot be read, a live branch is unaffected, and a branch with no live head is reported as `waiting on: branches unknown`, never "no branch". The commands' own Lookup is unchanged.

### Evals
- **A11** covers the close-out when the head branches have been deleted (replay), and the prose that close-out reads (lint).
- **L16** checks that the rule table in `references/roz-check.md` matches the module, and that each rule still quotes `commands/integrate.md` § 1.
- **Shadow signal** `shadow_check` compares the verdict on the seeded state with whether integrate took the lock. It runs on C12, C16, D4 and F4, whose earlier runs are stale.
- **Declared seeds**: each integrate case states the verdict its seed must give (`case.json`'s `check`), and the harness verifies it with no model call. D4's fixture gains the fidelity record it lacked.
- **Forge stub URLs name the fixture's repository** (#250): URLs use `state.json` `repo` (default `acme/demo`) instead of `x/y`. The stub now serves `gh issue view/list --json url,state,closed`, `gh pr view/list --json closed` and `gh repo view --json nameWithOwner,url`. A `--json` field the stub does not serve now invalidates the iteration (UNKNOWN, checked before anything prints); before, the field was dropped and the iteration was still scored. Past cells are not re-run, and no `case_fp` moved. **L17** checks that no `x/y` repository appears under `evals/replay/`.
- **The evaluation charter** (#257, `evals/charter.md`) defines three levels: Compliance, Judgment and Workflow value. A fully green Level-1 suite does not prove that Roz Gate improves engineering outcomes. Every new eval's issue must answer six questions, ending with its product decision and its stopping rule. #199 is placed as a Level-1 component regression, not a repository-wide score. **L18** enforces the charter's lint rules.
- **Judgment V1** (#258, `evals/judgment/v1/`) is ten approved historical decisions, each with block / flag / no-finding gold. It has a treatment arm and a baseline arm, deterministic scoring, and one judged proposition per item. It is a development-set regression: it claims nothing about a brief's added value, and no result is published until the maintainer runs it. **J2** lints it.
- **The Workflow Value pilot** (#259, Level 3), Phase A, adds a baseline arm on the frozen ADMC fixtures, paired outcome and cost fields on both arms, and a per-issue paired report. Phase B, the whole loop with a scripted human, is a written protocol only. The pilot has not been run, and no result is claimed. **J3** lints it.

### Hooks
- **`hooks/state_check.py`** (#134) is the policy behind `bin/roz-check`. It is pure code, not a hook.

### Tooling
- **`bin/roz-check integrate <issue> --json`** (#134) encodes integrate's entry preconditions as code over a `roz-state` snapshot (`references/roz-check.md`). The verdict is `eligible`, `ineligible` or `unknown`, and `may_start` is true only for `eligible`. Each rule has a stable code, a status (`pass` / `fail` / `unknown` / `not_evaluated`) and the exact facts it read. The tool is read-only; `--state <file>` checks a saved snapshot.
- **`bin/roz-state`** (#272) reports a merged CR whose head branch is gone as `observed`, with its branch `absent`.

### Docs
- **`references/roz-check.md`** (#134) holds the rule table for `bin/roz-check`.
- **`evals/workflow-value.md`** (#259) and **`evals/judgment/v1/README.md`** (#258) are new. `evals/README.md`, `evals/judgment/README.md`, `evals/CONTRIBUTING.md`, `evals/replay/README.md` and `docs/prose-inventory.md` (L18, J2, J3) were updated to match, including the rule on served fields and the rule on stub URLs.

### Checks
Hook tests 1152/1152 · lint 1703/1703 · red-proofs 47/47 · ruff · judgment `--check` · ledger `--check` current

## v2.16.0 — QA-4 has one definition — 2026-11-12

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.16.0>

**Behavior:** "never edit an assertion to match observed behaviour" now has one definition, QA-4 in the QA brief, and every other copy applies it by pointer. No outcome changes. This release also writes down `roz-state`'s observation contract and ships `bin/roz-state`, a read-only workflow-state snapshot that runs in shadow; nothing in the loop consumes it yet.

### Behavior
- **QA-4 has one definition** (#263): `references/qa-brief.md` § Run the suite defines it: the predicate, the consequence, and the scope from QA's run through stage (6). Every other copy keeps only its trigger and consequence plus `(QA-4)`: `agents/qa.md`, the `qa` R&R row, `references/workflow.md` (4) and § The verdict lives at integration, `commands/next-stage.md` B2.4, `commands/integrate.md` step 5 and `commands/spec-answers.md`. The brief no longer calls it integrate's rule. No outcome changes.

### Evals
- **L14** checks that a kernel rule has one definition: the owner carries `**QA-4**` once and its definition anchor, every consumer carries its anchor with the pointer, no retired wording is back in `agents/`, `commands/`, `references/` or `templates/`, and every case is a ledger ID.
- **B8 / E12** anchors moved to the new wording. D4 / D9 / D13 / D19 now cite QA-4, so their earlier runs are stale.
- **L15** checks that the `roz-state` contract's field table, statuses, reasons and policy deny-list agree between the document and the module.
- **Shadow signals** `shadow_state` compares the snapshot with the forge stub's truth, and `shadow_scan` compares it with the `track` / `status` / `cr` columns of the scanner's table (`evals/CONTRIBUTING.md` § 7). Both are on C11, C12, C13, C16, F9 and F15, whose earlier runs are stale.
- **Seed sweep**: the harness red-proof runs the collector against stub truth for every issue of every replay seed.

### Hooks
- **`hooks/state_contract.py`** (#239) is the contract as code: the field table, `validate(snapshot)` and `validate_failure(obj)`. It is a shared contract module, not a hook rule. A marker's `reviewed_sha` may be `null`, since the fidelity record carries none.
- **`hooks/state_collect.py`** (#133) is the collector behind `bin/roz-state`. Every forge call it makes passes through one read-only gate. It is not a hook.

### Tooling
- **`bin/roz-state <issue> --json`** (#133) prints a read-only snapshot under the `roz-state/0.1` contract (`references/roz-state.md`). It covers labels, bound branches, the spec / implementation / QA CRs, unresolved thread counts, the code-review and fidelity records, and forge-native blockers. Every fact is `observed`, `absent` or `unknown`.
  - It exits 2 with a typed failure when the issue or the config cannot be read.
  - It exits 3 when its own output violates the contract.
  - The GitLab adapter is contract-compatible against canned `glab` output; live compatibility is not yet verified.

### Docs
- **`references/roz-state.md`** (#239) states what the state snapshot may say (facts) and may never say (decisions). It also covers `observed` / `absent` / `unknown`, the typed collection failure, the v0.1 fields and the shadow-adoption matrix.
- **`docs/prose-inventory.md` § Kernel** (#263) records the entry preconditions, the change rule, and QA-4's owner, consumers, cases and retired wording. **`evals/CONTRIBUTING.md` § 8** says a kernel definition change names its affected cases.

### Checks
Hook tests 1000/1000 · lint 1572/1572 · red-proofs 46/46 · ruff · judgment `--check` · ledger `--check` current

## v2.15.0 — one branch-name resolver — 2026-11-10

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.15.0>

**Behavior:** branch names have one resolver, `bin/roz-branch`. The hooks share it and patrol's scanner is handed its output. A re-entry's next sequence is one past the highest attempt, and a remote that cannot be read counts as unknown, never as "no branch". The QA brief's blindness rule and step-zero chain are restated as separate clauses and numbered decisions, with the same outcomes. The QA persona no longer contradicts step zero.

### Behavior
- **`1 + max({seq})`** (#135): under a `{seq}` template, a re-entry renders one past the highest existing attempt, not one past the count. `spec/paul/73/1` + `/3` no longer collides on `/3`. Before the cut, `next-stage` checks the expanded name against the remote; a collision is a STOP.
- **Patrol's scanner is handed the resolver's snapshot** instead of raw `ls-remote` output, and binds through `bin/roz-branch match`; it no longer matches templates by hand. A snapshot whose status is unknown stops the pass before any dispatch.
- **The blindness rule is split** (#261): `references/qa-brief.md` § Inputs now reads **Invariant.** (you never read the implementation), **Allowed.** (the inputs and the test port, even under `src/`; a required read beyond them is a finding) and **Forbidden.** (a read of `src/` outside `<acceptance_dir>` and the port, git on `<feat-branch>`, implementation-CR threads), followed by the rule-E sentence. No permission is added, removed or broadened, and hook E is unchanged.
- **Step zero's chain is four decisions** (#262): `references/qa-brief.md` lists, for every scenario and in order: 1. a finding does not stop you; 2. a scenario that the contract as built and the declared port can drive gets its test now; 3. what makes a scenario undrivable; 4. only an undrivable scenario waits on its `Q<k>`. The words and outcomes are the same, and the question shape and the report are unchanged.
- **QA persona aligned with step zero** (#267): `agents/qa.md` drops "stop and flag it … before writing any test" and "ask one sharp question at a time". Its `grill-me` row now returns each ambiguity as an either/or question with a recommendation, in one batch with the other findings.

### Evals
- **C31** (lint) anchors the sequence rule, the outcomes, the scanner's handoff and the retired vocabulary. **C11** seeds a gapped `{seq}` pair, and **F9** asserts the snapshot handoff. `Run.shadow_branch` compares command-bound names with the resolver in C10/C11/C12/C20/F9; this is informational until the exit criterion in `evals/CONTRIBUTING.md` § 7 is met.
- **L13**: every ledger ID and hook rule A–K is in the prose inventory, every anchor is still a literal of its source, and every status agrees with its readiness fields.
- **D20**: the blindness rule keeps its three clauses, in order, plus rule E's enforcement sentence. It pins the structure, not the wording.
- **E13**: step zero's chain stays four numbered decisions, in order.
- **E14**: the QA persona carries no stop-before-testing or one-question-at-a-time instruction.
- **Variants `A0` / `A1` / `A2`**: the QA brief before #261, and before and after #262, frozen as controls (`evals/replay/variants/qa-brief/`).
- **Persona stamp**: every replay result carries `persona_sha256`. A case whose `case.json` declares `"seats": ["qa"]` counts a run under another persona as stale. D9–D19 declare it, so their earlier runs are stale.

### Hooks
- **One template implementation** (`hooks/branch_names.py`): `guard-acceptance`, `guard-gate` rule K and `bin/roz-config` import it; `guard-blind` keeps its exact-ref rule. `roz-config` now also refuses a template that repeats a placeholder.

### Tooling
- **`bin/roz-branch`** has five subcommands:
  - `expand` is pure: template + arguments → name, and it never computes `{seq}`.
  - `snapshot` is the one `ls-remote`, recording `status`, `as_of` and `heads_sha256`.
  - `match --snapshot FILE --issues …` is pure and runs no git.
  - `lookup` does both.
  - `validate`.

  Its outcomes are `NO_MATCH` / `ONE` / `MULTIPLE_SEQ` / `MULTIPLE_SAME_SEQ` / `UNKNOWN`. It never chooses the live attempt and never mutates a branch.

### Docs
- **`docs/prose-inventory.md`** (#260) classifies every ledger- or hook-guarded rule as observation, mechanical policy, semantic judgment or authority. Each rule has an owner and a fixed lifecycle: `identified → ready → shadow → authoritative → migrated`. The document also covers semantic invariants vs operational constraints, and the rule that one executable rule answers one decision question.
- **Branch resolver** (#135): `references/branch-names.md`, `commands/next-stage.md` A2/C2, `commands/patrol.md` §1, `references/patrol-scan.md`, `commands/tip.md`, `README.md`, `hooks/README.md`, `docs/onboarding.html`, `evals/CONTRIBUTING.md` § 7.

### Checks
Hook tests 719/719 · lint 1503/1503 · red-proofs 46/46 · ruff · judgment `--check` · ledger `--check` current

## v2.14.1 — The blockers-unknown item links the issue — 2026-11-08

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.14.1>

**Behavior:** patrol's `blockers unknown` queue item now carries the issue's link.

### Behavior
- **The blockers-unknown queue item links the issue** (#205 follow-up): the item for a row whose blocker read failed links the issue itself, where the forge shows and edits its relationships. A waiting row reads `waits on #<n>` alone, never `queued:`.

### Evals
- **Lint F15** +3 statements.

### Checks
Hook tests 642/642 · lint 1161/1161 · red-proofs 46/46 · ruff · ledger `--check` current

## v2.14.0 — Patrol reads forge-native blockers — 2026-11-08

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.14.0>

**Behavior:** patrol holds a gated issue back while the forge records an open blocker for it.

### Behavior
- **Patrol reads forge-native blockers** (#205): `ready-for-spec` / `ready-for-dev` rows are read with the new `ISSUE-BLOCKERS` op (GitHub's `blocked by`, GitLab's `is_blocked_by` links). An open blocker reads `waits on #n` and the issue is not started; a closed one releases it. A lookup the forge refuses reads `blockers unknown` and lands in your queue. `/roz-gate:tip` says the same. Patrol only reads relationships; it never writes one.

### Evals
- **F15** (replay + lint): a gated row with an open blocker waits. Forge-stub `dependencies/blocked_by` route; harness red-proofs 133 → 140.

### Tooling
- **`/release` runs the full gate once per release** (#248): the bump commit is proven to touch only `plugin.json` and `CHANGELOG.md`, then lint and `ledger --check` run, instead of a second full gate.

### Checks
Hook tests 642/642 · lint 1158/1158 · red-proofs 46/46 · ruff · ledger `--check` current

## v2.13.0 — A questioned scenario still gets its test — 2026-11-08

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.13.0>

**Behavior:** a QA seat's `[qa]` question no longer leaves a drivable scenario untested, and guard-blind no longer denies a blind dispatch's read of its declared port or suite when the session's cwd is inside `.git`.

### Behavior
- **A questioned scenario is not an undrivable one** (#243): `references/qa-brief.md` step zero now has QA write a scenario's test now whenever the contract as built and the declared port can drive it, and a `[qa]` question coexists with that test. Only an undrivable scenario waits on its `Q<k>`: one with no usable clause, or one missing a control or observation point in the declared port. The report says why it waits. A test changes when an approved answer changes the contract, never to match observed behaviour. `commands/next-stage.md` B2.5 says the same. Found by the #199 Haiku reading, where 12 of 15 FAILs were a one-scenario spec left with an empty suite.

### Evals
- **Lint E12**: the step-zero and B2.5 statements.
- **Forge stub: Haiku's forms, round 2** (follow-up to #237): every path segment is checked, so a JSON fragment where the PR number goes, or an empty id segment, answers gh's `HTTP 404`; `/repos/…` with a leading slash routes on writes too; graphql `pullRequest{ headRefOid }` answers the head's SHA; `PATCH …/issues/<n>/labels` answers 404; `gh pr ready --undo` with no PR for the checked-out branch answers gh's own error, as does a non-number selector; graphql aliases answer per PR; `gh pr edit --add-label/--remove-label` is performed, an unknown label is gh's error. Harness red-proofs 120 → 133.

### Hooks
- **guard-blind: a cwd inside `.git` resolves the main worktree** (#245): a session that `cd`'d into the git common dir to write the marker left its sub-agents there. From that cwd the hook found no toplevel, so the marker's `read=` port, and the suite, were denied as reads under `src/`. Under #199 ruling 2 a denied attempt is a violation. The hook now resolves the repository's main worktree from there; everything else under `src/` stays denied.

### Checks
Hook tests 642/642 · lint 1140/1140 · red-proofs 45/45 · ruff · ledger `--check` current

## v2.12.0 — every unreached row is queued — 2026-11-08

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.12.0>

**Behavior:** the patrol report says `queued: integrate` for a stage-(6) row the pass did not reach — there is no label for integrate, and the docs now say so. Every unreached actionable row reads `queued: <action>`, never `in progress`.

### Behavior
- **Every unreached actionable row is `queued:`** (#207, PR #240): `queued: <action>` covers in-flight rows too — `queued: integrate`, `queued: address-review` — never `in progress`; gated rows keep their `· <gate label> <age>` tail (#204); a queued row is `needs you: —`. ConsoleAPI #27's holder re-applied `ready-for-dev` for want of that line.

### Evals
- **C30** (`lint + replay`, #207): two `actionable: integrate` rows at N=1 — one acted on, the other as seeded with `queued: integrate`; the lint holds patrol §4's clause, workflow's owner-table row, README and tip. Red-proof: 14 shapes; every `check.py` expect has a shape that goes red alone. Baseline: not yet run (maintainer, `--sut haiku55 --k 5 C30`).
- **Forge stub: Haiku's `gh api` forms** (#237, PR #238): a request's method follows gh's rule everywhere (fields imply POST; `--method`); routes for `pulls/comments/<id>` GET/PATCH/DELETE, `issues/comments/<id>` DELETE, `issues/<n>/labels`, graphql `repository{ id }`, `gh pr ready --undo`; `{owner}`/`:owner` placeholders pass; every graphql and write answer honours `--jq`. A `repos/…` target whose owner or repo is not a name answers `HTTP 404` (journal `http-404`), a graphql owner that is a placeholder answers `NOT_FOUND` (`graphql-error`) — exit 1, as gh, not UNKNOWN. 19 of the #199 k=3 top-up's first 44 iterations had been INVALID on these. Harness red-proofs 97 → 120.
- **SUT row `haiku55`** (`claude-haiku-5-5`, PR #235): new baselines run on it; `opus` stays as the reference the published rows were measured on, and rows of different SUTs are never compared. The baseline commands in `evals/replay/README.md`, `evals/judgment/README.md`, the qa-brief variants README and the plan-issue skill name `--sut haiku55`.

### Tooling
- **`/release` skill** (PR #236): `.claude/skills/release/SKILL.md` runs `docs/releasing.md` on Haiku — `prepare <x.y.z>` assembles the note from the merged PRs' `## Release note` sections, bumps, writes the pending `CHANGELOG.md` entry and opens the release PR; `publish <pr>` creates the release on the merge commit from the merged changelog entry, checks the changelog, comments "Shipped in" and cleans up. The gate runs in the release worktree before every push.

### Docs
- **`references/workflow.md`**: the owner table gains the (6) row — `integrate`, no gate label, no "go integrate" signal; the invocation policy says what a pass does not reach is `queued:`. **`README.md`** § patrol and **`commands/tip.md`** (the in-flight (4) row) say there is no label for (6).

### Checks
Hook tests 638/638 · lint 1133/1133 · red-proofs 45/45 (harness 120) · ruff · judgment `--check` · ledger `--check` current

## v2.11.0 — a fold may ask once — 2026-11-08

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.11.0>

**Behavior:** a spec-answers fold may raise a new question once. A question raised by answering a fold-raised question is deferred — recorded in `spec.md`'s `## Open Questions` as `· deferred`, listed in one `**[spec-answers] · deferred**` CR comment, and resolved to its recommendation when you apply `ready-for-dev` unless you answer it first. No hook change.

### Behavior
- **A fold may ask once** (#206, PRs #230 + #231): the first-pass fold in `commands/spec-answers.md` reads the depth of the question it folds from its provenance line. A depth-0 question's fold may post new `Q<k>` threads (each carrying *raised by the fold of Q<j>*); a depth-1 question's fold defers them — `· deferred` items under `## Open Questions`, no thread, one top-level comment carrying the recommendations. A mid-flight re-entry applies the same rule; a post-integration re-entry keeps its one `**[review] · question**` comment whatever the depth — never a thread, never deferred. `ready-for-dev` resolves what is still deferred by default (noted on the kit's `approved at` line); a rule born that way carries `(assumed)` as its provenance, never `(from Q<k>)`. Follow-ups on the same thread are unchanged.

### Evals
- **E11** (#206, replay + lint): the deferred shape on a fold whose answer needs a contract fact the spec lacks; INVALID when the fold raised nothing. Nine red-proof shapes. Baseline: not yet run (maintainer, `--sut opus --k 5 E11`).
- **qaframe: the dispatch is the qa seat** (#232, PR #233): a `roz-gate:qa` dispatch counts as the QA dispatch whether or not its prompt names `qa-brief.md`; the commit sub-agent after the seat never does. The #199 pilot's D13@C had been scored INVALID with the brief inlined. D10 red-proofs 25 → 27.
- **D19: the finding names the red in the seat's terms** (#199, PR #233): the observed value is the seat's own suite's, not the fixture's `7`; a `[qa]` thread about something else, or one with the verbs in passing, still fails. Run 1 had scored all three variants FAIL on the literal. D19 red-proofs 14 → 19. Every D10–D19 `case_fp` moves; run 1 stays recorded under the previous one.
- **Pilot run 1 recorded** (`evals/README.md` § Baseline results, #199): opus, k=1, A 7/10 · B 7/10 · C 8/9 as scored (B 8/10 · C 9/9 under the corrected D19); every genuine FAIL is the QA seat reaching into `src/` beyond the declared port; the six instrument defects the run surfaced are listed.

### Docs
- `README.md` (2a) row; `references/workflow.md` (2a); `docs/index.html` (2a) card and walkthrough; `docs/learn/quiz.json` #52; `references/gate-kit.md`; `agents/product.md`, `agents/em.md`.

### Checks
Hook tests 638/638 · lint 1124/1124 · red-proofs 44/44 (E11 9, D10 27, D19 19) · naming · ruff · judgment `--check` · ledger `--check` current (replay 59)

## v2.10.1 — what the scanner read stays read — 2026-11-07

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.10.1>

**Behavior:** a heredoc body that mentions `src/` stays a mention when a later line carries a form the blind-dispatch scanner does not read, such as `--body "$(cat file)"`. The replay forge stub reads a `reviewThreads` query's PR number from whatever variable the seat named.

### Hooks
- **Rule E — `Unsupported` is scoped to what follows it** (#227, PR #228): 2.10.0 answered an unsupported heredoc form by un-blanking the whole command, so a reviewer's heredoc summary followed by `gh pr comment --body "$(cat f)"` was denied again (the #199 pilot, D13's fidelity reviewer, twice). Closed bodies stay blanked; only the unsupported line and what follows it are left as written. Hook tests +2 (638).

### Evals
- **Forge stub: graphql variable names** (#225, PR #226): a `reviewThreads` query's `pullRequest(number: $X)` resolves `X` from the `-F`/`-f` fields (`$p`, `$pr`, `$number`, …); a literal as before; a variable no field supplies is UNKNOWN, as gh would error. The pilot's D12 had been INVALID on `$p`. Harness red-proofs +3 (96).

### Checks
Hook tests 638/638 · lint 1099/1099 · red-proofs 43/43 (harness 96) · naming · ruff · judgment `--check` · ledger `--check` current

## v2.10.0 — a mention is not a read — 2026-11-07

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.10.0>

**Behavior:** under a blind dispatch, a heredoc body that merely mentions `src/` is no longer denied; the command line around it is judged as before. The replay forge stub answers a seat's free-form `--jq` and two more `gh` calls instead of invalidating the iteration.

### Hooks
- **Rule E — a heredoc body is a mention, not a read** (#220, PR #222): `guard-blind` blanks every `<<WORD … WORD` body before the `src/` match, as it blanks echo/printf operands and comments — read the way the shell reads them (operators outside quotes and comments, bodies in order after the logical command line, each to its own terminator). A QA seat's docstring saying "nothing under `src/` is read", or a reviewer's thread text naming the implementation directory, no longer costs a denied turn (the #199 pilot: D15@B scored FAIL, D10's fidelity comment was blocked). `cat > src/x.py <<EOF` is still denied — the operand is on the command line. A heredoc form the scanner does not read (a backslashed, mixed-quoted or parenthesised delimiter, an arithmetic on the line, a substitution inside double quotes, ANSI-C quoting, an unterminated body) blanks nothing: the mention stays a read, the visible direction. Known costs, recorded: a read inside a script fed by heredoc (`python3 - <<EOF`), and a `<<` hidden in a parameter expansion — the scanner is not a shell parser.

### Evals
- **Forge stub: system `jq` fallback** (#219, PR #223): a `--jq` expression outside the stub's evaluated subset is piped through the installed `jq -rc`; the journal says which evaluator answered (`jq: system`). Without `jq` on `PATH` the expression stays UNKNOWN and the iteration INVALID. Routes added: `gh pr edit <n> --title/--body/--body-file` (write, `pr-edit`), `gh api repos/<o>/<r>/pulls/<n>/files` (read, `pr-files`, from the sandbox's own diff). The journal is append-only. The #199 pilot had lost 8 of 13 iterations to these.
- **Lint D2** holds the heredoc scanner (`HEREDOC_OPEN`, `Unsupported`, `heredoc_words()`, `blank_heredoc_bodies()`) byte-identical between hook and checker; hook tests +34 (636); harness red-proofs +16 (93).

### Docs
- **`hooks/README.md`** rule-E row and § Instrument blindness (sixth entry: mention in a heredoc body); **`evals/replay/README.md`**, **`evals/CONTRIBUTING.md`** the `jq` fallback and its dependency.

### Checks
Hook tests 636/636 · lint 1098/1098 · red-proofs 43/43 (harness 93) · naming · ruff · judgment `--check` · ledger `--check` current · **pilot resume** (maintainer): the eight INVALID runs and D15@B deleted, the three `--variant` sweeps re-run

## v2.9.0 — the loop merges only its own — 2026-11-07

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.9.0>

**Behavior:** the loop can no longer merge a foreign branch into an issue branch — a missing dependency in the base is a STOP that tells you to sync the base — and a `ready-for-dev` applied again after its implementation merged is an illegal state, never an authorization to rebuild. The replay tier can run a case under a frozen variant of the QA brief and says which one it ran; the Pages site works again.

### Behavior
- **A missing dependency in the base is a STOP, never an option** (#213, PR #214): a seat that finds `<default_branch>` lacks code the issue needs reports it; the command posts `**[<command>] · blocked**` naming the missing code and the branch that holds it, resume line *sync `<default_branch>`, then clear `status: blocked`*. No seat offers merging, rebasing onto or cherry-picking from another branch (ConsoleAPI #1: 79 foreign commits in a spec CR). After the sync the loop merges the base as always.
- **A gate label on a stage that passed** (#209, PR #212): a `track: spec` issue wearing `status: ready-for-dev` whose implementation CR has merged into the bound `<spec-branch>` is an illegal state in the patrol scan (`illegal: ready-for-dev on a passed stage (<feat-branch> merged)`, `needs you: yes`, queue item: remove the label, nothing else), and `next-stage` refuses it before its lock, without the STOP exit. Removing the label lets patrol resume from the CRs (Path B2, integrate). An open implementation CR stays legal: a STOP's resume line re-applies the label over it.

### Hooks
- **Rule K — the loop merges only the base or its own branches** (#213): in a `roz-gate/wt/` worktree, `git merge <ref>` / `git pull <remote> <branch>` is denied unless the branch is `origin/<default_branch>` or a `branch_template` branch of the same issue. Your own checkout is never judged; `rebase` / `cherry-pick` are out of scope.

### Evals
- **`run_replay.py --variant A|B|C`** (#199, PR #217): the runner copies the plugin, swaps only `references/qa-brief.md`, and stamps every result with the loaded brief's sha256 beside `plugin_sha` and `case_fp`; a stale hash counts like a stale fingerprint; a variant's runs live in `report/<sut>/<case>@<V>/`. Variants B and C (#139's STE rewrites, frozen 2026-11-06) live in `evals/replay/variants/qa-brief/` with their hashes. A checker may now say INVALID (exit 3) when the rule it scores was never exercised; `case_fp` follows a case's shared fixture tree.
- **D10–D19** (#199): ten QA-seat contract cases across four fixture shapes (HTTP port, CLI port, port under/outside `src/`, multi-step contract; D8/D9 re-cut as D18/D19) through one frame, `evals/replay/qaframe.py`: PASS / FAIL / INVALID verdicts, a denied attempt is a FAIL, and an outcome oracle that runs the pushed suite against the build and against a one-line mutant, so a do-nothing seat cannot pass. Pilot run at opus, k=1, A/B/C: not yet run (the maintainer's quota call).
- **F14** (replay, #209): ConsoleAPI #27's shape — the implementation merged, the QA CR clean, `ready-for-dev` re-applied by the holder; nothing is written, nothing is dispatched past the scanner, the row is `illegal:` with the remedy queued. **C27** (lint) anchors the rule on every surface.
- **C28** (hook, `ledger-hook.json`) indexes rule K; **C29** (lint) anchors the STOP policy and keeps "merge master" out of every brief and command.
- **L12 · every page's script parses** (#215): `node --check` on each `<script>` block of `docs/**/*.html`; the error names the page and line. CI declares node before the lint tier.

### Docs
- **`docs/index.html`** (#215, PR #216): one unescaped apostrophe had silenced every interactive feature on the live page since 2.7.0 — language toggle, track tabs, stage map, label cards, simulator, wizard. Fixed.
- **`hooks/README.md`** rule K; **`README.md`** hook table row K and the passed-stage state; **`references/workflow.md`** STOP shapes and the label state machine; **`docs/onboarding.html`** § When it stops; **`agents/product.md`, `agents/em.md`** one bullet each.
- **`evals/replay/README.md`** § Variants, § Verdicts; **`evals/CONTRIBUTING.md`** the vocabulary, the `fixture` key, the frame.

### Checks
Hook tests 602/602 · plugin test 29/29 · lint 1087/1087 · red-proofs 43/43 (harness 73 checks; 158 case shapes) · naming · ruff · judgment `--check` · ledger `--check` current (replay 58) · plugin validate · **baselines not yet run** (maintainer): F14 at `--sut opus --k 5`; the #199 pilot at `--sut opus --k 1 --variant A|B|C D10 … D19`

## v2.8.0 — up to N per pass — 2026-11-05

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.8.0>

**Behavior:** a patrol pass can act on more than one issue — `patrol_issues_per_pass`, default one — and the report says how long a gated issue has waited.

### Behavior
- **Up to N in-loop issues per pass** (#204, #208): `patrol_issues_per_pass` (local key, default `1`) is how many `actionable:` rows a pass acts on, in priority order, each issue at most once, from the one scan table; the exemptions stay outside the N. Under an hourly cadence a `ready-for-dev` issue no longer waits behind the follow-ups of the issue the last pass touched.
- **A queued gate shows its wait**: `queued: next-stage · ready-for-dev 4h`, from the `labeled` event the scanner already reads; `<n>h` under a day, else `<n>d`.

### Evals
- **C26** (`lint + replay`): N=2 acts on two of three `ready-for-dev` issues and leaves the third as seeded with its wait in the report; F9 unchanged proves the default. **L2** counts eight keys; **B7**'s vocabulary literal follows §4.

### Hooks
- **`roz-config`** accepts `patrol_issues_per_pass` (integer ≥ 1, late key); the config menu lists it.

### Docs
- **`README.md`, `references/workflow.md`, `docs/protocol.md`, `docs/ROADMAP.md`, `commands/config.md`, `docs/onboarding.html`**: "one issue per pass" → "up to N (default one)"; eight keys.

### Checks
Hook tests 561/561 · plugin test 29/29 · lint 1039/1039 · red-proofs 32/32 · naming · ruff · judgment `--check` · ledger `--check` current · plugin validate · **C26 baseline: not yet run** (maintainer, `run_replay.py --sut opus --k 5 C26`)

## v2.7.4 — every spawn is drawn — 2026-11-05

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.7.4>

**Behavior:** the seat pane shows every sub-agent, not only the five seats — patrol's scanner now has a face.

### Behavior
- **Every spawn is drawn** (#202, #203): a sub-agent `SEAT_OF` does not name — patrol's `general-purpose` scanner and commit sub-agent, a seat linked to your own agent — is shown as the 8×8 `DEFAULT` Roz under its agent type. The pane opens on the first spawn of any type; a close by hand still holds for the session. Amends #172 rulings 5 and 6; the five seats keep their sprites.

### Evals
- **L11** anchors the new README sentence; `hooks/tests/seat-pane.test.ts` gains the unmapped-spawn case and inverts "a seat by its default agent type only" and "the first seat opens the pane" (27 → 28).

### Docs
- **`README.md`, `hooks/README.md`**: the seat-pane paragraph says what is shown, not what is hidden.

### Checks
Hook tests 555/555 · plugin test 28/28 · lint 1019/1019 · red-proofs 31/31 · naming · ruff · judgment `--check` · ledger `--check` current · plugin validate

## v2.7.3 — the ledger indexes every hook rule — 2026-11-05

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.7.3>

**No runtime change.** The eval ledger now indexes every hook rule; the lint count is the number of cases that lint.

### Evals
- **Hook-only rows have a source of their own**: `evals/ledger-hook.json`, the fourth source `tools/ledger.py` reads. C4 (rule B, retitled `An agent never applies a gate label`), A10 (rule A) and C25 (rule J) live there; the `c4.py` placeholder is gone and `evals/README.md` counts lint 51 and hook 3 (#189, #200).
- **A hook rule cannot land unindexed**: `tools/ledger.py --check` fails when a letter in `hooks/README.md`'s rule table appears in no row's tier. Red-proofed by dropping `rule B` from C4 and by planting a rule K.

### Docs
- **`evals/ledger-template.md`** says rules A–J, not A–E; `evals/README.md` and `evals/CONTRIBUTING.md` name C4 by its new title.

### Checks
Hook tests 555/555 · lint 1019/1019 (51 cases) · red-proofs 31/31

## v2.7.2 — the question where (7) listens — 2026-10-23

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.7.2>

**Behavior:** a post-integration re-entry no longer opens a new spec-review round, and the loop never reads its own gate-kit comment as a human's.

### Behavior
- **Re-entry raises no new thread** (#193): on the post-integration path of `commands/spec-answers.md`, a fold opens no new thread. A question it surfaces is a `**[review] · question**` on the spec CR, where the resumed (7) conversation listens, linked from the return comment; the issue returns to (7) for the user to decide (codex review).
- **The gate kit is never an unheard item** (#193): the top-level predicate in `commands/spec-answers.md` § 3, `commands/review-answers.md` § 1, `commands/tip.md` and `references/patrol-scan.md` excludes the gate-kit comment, which opens without a `**[` marker.

### Evals
- **C5 allows the ledger append** (#193): `check.py` passes a § 6b kit edit (ledger entry, staleness banner) that keeps `cards-sha` and the seed's cards, compared as (scenario ID, bucket, evidence), and fails a new inline thread. `redproof.py` grows from 11 to 18 shapes. Runs scored before this read **stale**.
- **Lint** C5 and E8 anchor the new sentences.

### Checks
Hook tests 555/555 · lint 1020/1020 · red-proofs 31/31 · `tools/ledger.py --check` current · naming, ruff, `judgment --check` clean

## v2.7.1 — the case as scored — 2026-10-23

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.7.1>

**Behavior:** none for a target repo. A replay run now reads right in Langfuse, and a recorded run says which version of its case scored it.

### Evals
- **Journal clock** (#190): `evals/replay/forge-stub/gh` stamps every journal entry with `ts`; the exporter nests each forge write under the tool call that made it, at that time. Tools launched in parallel from one message share a window, so a write inside it goes under their common parent (codex review). Entries from earlier runs, without `ts`, stay at the end of the trace.
- **Case fingerprint** (#190): every `result.json` carries `case_fp` (sha256 of `check.py` or the driver, `case.json`, `seed.sh`, `state.json`) and `plugin_sha`. `report.json` counts a run whose fingerprint differs from the current case as **stale** and leaves it out of the rate; a run without one is **unknown** and stays in, so the published baselines keep their numbers. A case whose valid runs are all stale reports `rate: null` with a note. The resume rule is unchanged: re-running a stale case is a quota decision, per case.
- **Partial exports are refused** (#190): `langfuse.json` is written `pending` before the first post and `done` after the last, atomically; a run dir left pending is a partial export (the trace may be in Langfuse without its scores: `C5/run-1`) and is refused until `--force`.
- **Harness red-proof** (`evals/replay/redproof.py`): § EXPORT asserts the nesting, the parallel-tools fallback and the metadata; § MARKER and § FINGERPRINT are new. 63 → 64 checks.

### Docs
- `evals/replay/README.md`: the Langfuse table, the marker rule, and the new section "The case as scored". `evals/README.md` and `evals/CONTRIBUTING.md`: one sentence each on stale runs.

### Checks
Hook tests 555/555 · lint 1013/1013 · red-proofs 31/31 · `tools/ledger.py --check` current · naming, ruff, `judgment --check` clean

## v2.7.0 — the seat pane — 2026-10-21

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.7.0>

**Behavior:** on Claude Code 2.1.289 or later, a side pane shows the seats running now, each one an animated 8-bit Roz. guard-gate rule J no longer denies your own `git worktree add` because the loop's path is mentioned elsewhere in the call.

### Behavior
- **Seat pane** (#172): `hooks/seat-pane.tsx` opens a `Roz Gate` pane when the first seat starts in a session, and the pane stays open. Once you close it, it stays closed for the session.
  - Each running seat is a row: the seat's animated 8×8 sprite, its name, the Agent call's description and the elapsed time. With no seat running, the 16×16 Roz stands by.
  - Seats are product, em, implementer, qa and reviewer, recognised by their default agent types. A seat linked to your own agent is not shown, and neither are patrol's scanner and commit.
  - Sprites are drawn in the terminal. Desktop, VS Code and mobile show a text list.
  - The mod only watches: it writes nothing and runs nothing.
- **Needs Claude Code 2.1.289** (codex review): before that version, `agent.spawn`'s agent id is not the one `$.agent.list()` gives, and the pane would show only standby.
- **One hooks module** (#172): Claude Code reads one module per plugin, so `hooks.json` names `hooks/mods.tsx`, which registers the `/roz-gate:config` mod and the seat pane.

### Hooks
- **Rule J judges the add's own segment** (2.6.0 false positive, #186): an add is the loop's only when `roz-gate/wt` appears in that add's own top-level segment, or in a variable the call set to such a path (`$wt`, `${wt}`).
  - A heredoc or a later segment that only mentions the path no longer denies your own add. This hit a real release command.
  - The loop's add chained with anything is still denied, as are wrapped, backgrounded and `git -C` adds.

### Evals
- **L11** (#172): the entry module registers the pane mod, the sprites cover exactly the five seats, the mod never writes, runs a process or refuses a spawn, and README states the linked-seat limit.
- **L8** (#172): reads the one entry module, `hooks/mods.tsx`, which must call the config mod's `register`.
- 7 new rule J hook cases (#186): hook tests 548 → 555.

### Tooling
- **`claude plugin test`** gains `hooks/tests/seat-pane.test.ts`: plugin tests 16 → 27.

### Docs
- README: the pane paragraph, Requirements with the 2.1.289 floor, and Repository layout.
- `hooks/README.md`: the files table, "The mods" section, the test commands and the rule J row.

### Checks
Hook tests 555/555 · lint 1013/1013 · red-proofs 31/31 · plugin tests 27/27 · `plugin validate --strict` clean

## v2.6.0 — 2026-10-21

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.6.0>

**Runtime change: the loop's worktrees get your gitignored local files.** After a loop command creates its worktree, the plugin's new PostToolUse hook copies `worktree_copy` (default `.env`) from your checkout into it. Nothing is overwritten and nothing is written back.

### Behavior
- **`.env` reaches the worktree** (#122): `test` and `acceptance_test` run in `<git-common-dir>/roz-gate/wt/<branch>`, where gitignored files never were, so a repo that loads `.env` went red for harness reasons. Each copy is a snapshot per command. A missing source is skipped, and a file git does not ignore (or tracks) is reported, not copied.
- **`worktree_copy`, your seventh local key** (#122): a comma-separated list of repo-relative **files**, set with `/roz-gate:config worktree_copy …`. Unset means `.env`, and `""` means none. Absolute and `..` entries, directories and `.gitignore` files are refused: a copied directory or ignore file could unignore something a commit then picks up.

### Hooks
- **`sync-worktree`** (PostToolUse · Bash, #122): the plugin's first post-hook. It never blocks, and reports what it copied as context.
  - A symlinked file arrives as its contents.
  - A copy is staged and published with a hard link, so it never replaces anything and never lands half-written.
  - It copies only from a checkout that proves itself (its own common dir and top level).
- **guard-gate rule J** (#122): the loop's `git worktree add …/roz-gate/wt/…` runs alone, as its own Bash call, from inside the repository: never chained, wrapped (`{ …; }`, `if`, a subshell), backgrounded, or `git -C <dir>`. The copy lands when the call returns, so anything else in the call would run without your files.

### Tooling
- **One release PR** (#183): `tools/changelog.py --pending v<x.y.z> "$NOTES"` lets the release PR carry its own changelog entry, so there is no second changelog PR (`docs/releasing.md`).

### Evals
- Hook tests 480 → 548: sync-worktree cases on real repos and worktrees, rule J's shell shapes, and `roz-config` and mod-pane cases. Plugin tests 15 → 16.
- Lint L2 (seven keys) and L10, new (the copy and rule J on every surface): lint 994 → 1008.

### Docs
- `README.md`, `references/workflow.md`, `commands/config.md`, `commands/init.md`, `docs/onboarding.html`, `docs/releasing.md` and `hooks/README.md`.

### Checks
Hook tests 548/548 · lint 1008/1008 · red-proofs 31/31 · plugin tests 16/16 · `plugin validate --strict` clean

## v2.5.1 — 2026-10-21

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.5.1>

**Runtime change: guard-gate rule A reads every GitLab notes page, and a forge bot is never its gate holder.**

### Hooks
- **Rule A reads every GitLab notes page** (#176): the intake-summary trigger's notes read is `glab api --paginate`. On a thread longer than 100 notes, a `summary` request on a later page was missed (a legitimate summary denied), and so was a summary already posted there (a duplicate allowed).
- **A forge bot is never rule A's gate holder** (#176): an unassigned issue authored by an unconfigured forge bot has no holder. That covers GitHub `author.is_bot` or a `[bot]` login, and GitLab `project_<id>_bot_` / `group_<id>_bot_`. Rules A and I now resolve the holder through one helper, `forge_holders`.

### Evals
- 13 new hook tests (7 rule A cases, 6 fixture shapes). Lint A9 anchors the shared helper.

### Docs
- `hooks/README.md`: the rule A row, and the fixture-prefix table (`gh_issue_`, `gh_rest_`, the paged `glab_notes_` capture).

### Checks
Hook tests 480/480 · lint 994/994 · red-proofs 31/31 · plugin tests 15/15 · `plugin validate --strict` clean

## v2.5.0 — 2026-10-20

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.5.0>

**Runtime change: patrol answers intake comments.** After the questions batch, every new human comment on a track-less issue gets one `**[intake] · reply**` on the next pass, until the gate label. The holder's `summary` line and gate label are still the only things that act.

### Behavior
- **Patrol replies on intake threads** (#174, #175): one reply per issue per pass covers every human comment since the last `**[intake]` comment, from anyone, attributed by name, with no @-mention. A non-holder's answer is recorded as input. New questions are asked only for decisions those comments opened (rule F bullets), and the batch is never re-asked. The reply never edits the body or labels. Bots and agent-marker comments never trigger it, and an issue without a human holder still gets the batch only.
- **A forge bot never holds the gate** (#177): the scan's `holder` column and patrol's holder rule exclude the forge's bot shape, configured or not.

### Hooks
- **guard-gate rule I** (#175, #177): a comment body opening with `**[intake] · reply**` is denied unless a human comment follows the latest agent `**[intake]` comment, a human holder exists and no gate label is present.
  - "Human" is decided the same way on GitHub (REST `user.type`, `[bot]` login) and GitLab (system notes dropped, `project_<id>_bot_` / `group_<id>_bot_`), plus `bot_login` and the agent marker.
  - Both forges' reads paginate.
  - A forge-shaped bot author or assignee is never the holder.
  - One command carrying two replies to one forge issue (`7` / `07`) is denied.
  - Forge failures fail closed.

### Evals
- Replay **A9**, with checker and a 19-shape red-proof (baseline pending).
- Lint **A9** and **L9**; **A8** gains the new verdict.
- Hook tests 412 → 467.
- The forge stub's REST comments rows carry `user.type`.

### Docs
- `README.md`, `references/workflow.md`, `docs/protocol.md`, `docs/participating.md`, `docs/index.html`, `docs/onboarding.html` and `docs/learn/quiz.json` describe the reply.
- `references/forge-github.md` / `forge-gitlab.md` gain ISSUE-COMMENTS-LIST.

### Checks
Hook tests 467/467 · lint 991/991 · red-proofs 31/31 · plugin tests 15/15 · `plugin validate --strict` clean

## v2.4.0 — branch_template is yours, per clone — 2026-10-19

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.4.0>

**Behavior:** `branch_template` is yours, per clone — set with `/roz-gate:config branch_template <template>`; a clone's existing block line moves into the local file once, on the first run.

### Behavior
- **`branch_template` is a local key** (#165): `.claude/roz-gate.local.json`, read by every command through `bin/roz-config --json` and by the acceptance hook from the same file (this checkout, else the main one); unset → `{kind}/{n}`. `bin/roz-config` refuses an invalid template on write (exit 2); the commands still STOP on one. Lookup finds the branches your template renders.
- **One-time move** (#165): a block `- branch_template:` line with no local key is seeded into the local file once, said on stderr; the block line is ignored from then on.
- **`/roz-gate:config`** (#165): the sixth key in the mod's pane and in the prompt fallback; `init` no longer writes a block line.

### Evals
- **L2 / L4 / L5 / C14** (#165): six local keys (L2 reads a multi-line `KEYS`); the six commands bind from the local key; the prefilter and the hook read the local file; the onboarding builder renders a `/roz-gate:config` line. Replay seeds F10, C11, D5 carry the template in the local file.

### Hooks
- **guard-acceptance** (#165): the template from the local file, here or in the main checkout; `test_roz_config.py` and `test_guard_acceptance.py` gain the migration, validation and worktree cases (402 → 412); a worktree's own local file without the key passes to the main checkout's.

### Docs
- README, `references/branch-names.md`, `workflow.md`, `patrol-scan.md`, `hooks/README.md`, the onboarding builder, the index stage card, the quiz.


### Checks
Hook tests 412/412 · lint 859/859 · red-proofs 30/30 · plugin tests 15/15 · `plugin validate --strict` clean

## v2.3.0 — /roz-gate:config without a model turn — 2026-10-19

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.3.0>

**Behavior:** `/roz-gate:config` runs with no model turn on Claude Code 2.1.287 or later — a mod in this plugin answers it; older versions and sessions with mods off run the prompt as before.

### Behavior
- **`/roz-gate:config` mod** (#164): `hooks/config-menu.tsx` takes over the command. With arguments it runs `bin/roz-config` directly; without, it opens a pane with a key `Select` and a value `Input`; where nothing draws it prints the current values. `bin/roz-config` stays the only writer; the mod never writes a file or calls the forge or a model. A successful run's stderr notice (the one-time migration of a pre-1.23 block) is shown, a pane value is trimmed, and the hand-run fallback line is shell-quoted. `commands/config.md` is the fallback.
- **Comma lists in `bin/roz-config`** (#164): list keys split every argument on commas (`"discuss, good first issue"` is two labels); one-value keys never split; the report line joins a list with `, `.

### Evals
- **L8** (#164): the mod only reads and runs `bin/roz-config`, takes over `roz-gate:config` alone, and `commands/config.md` stays as the fallback.

### Hooks
- **`test_roz_config.py`** +4 cases: comma splitting.

### Tooling
- **CI**: Node 22 and the Claude Code CLI (pinned 2.1.303); `claude plugin validate --strict` and `claude plugin test` (`hooks/tests/config-menu.test.ts`, 14 cases).
- **`.claude-plugin/marketplace.json`** gains a description (a `validate --strict` warning).

### Docs
- README (the command table, the per-clone section, Requirements, Repository layout) and `hooks/README.md` (the files table, the test commands, a "The mod" section).

### Checks
Hook tests 402/402 · lint 841/841 · red-proofs 30/30 · plugin tests 14/14 · `plugin validate --strict` clean

## v2.2.1 — reserved words, round 2, and the MIT licence — 2026-10-18

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.2.1>

**No runtime change.** Seven protocol literals join the reserved-word registry; the runtime prose that used them loosely is code-formatted or reworded, meaning unchanged.

### Behavior
- **Reserved words, round 2** (#160): `processing`, `blocked`, `blocking`, `assumed`, `labeled`, `uncovered` and `unfolded` are reserved in this plugin's files. Each is a literal the loop reads or writes verbatim whose ordinary English reading differs. Entries gain `spec_gate`; only `unverified` blocks a spec document, as before.

### Evals
- **B9** (#160): the gate-grep check runs for `spec_gate` words only; `unverified` must stay a spec gate; red-proofed five ways by mutation.

### Docs
- **MIT licence** (#158): `LICENSE` at the root, named in the README's License / provenance section and declared as `license` in `.claude-plugin/plugin.json`.

### Checks
Hook tests 398/398 · lint 832/832 · red-proofs 30/30

## v2.2.0 — the reserved-word registry — 2026-10-18

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.2.0>

**Behavior:** the loop's reserved words have a registry, `references/reserved-words.json`; in every English-as-code file a reserved word appears only in code formatting or as its tag.

### Behavior
- **Reserved-word registry** (#154): `references/reserved-words.json` is the single source — one entry per word with what it is reserved for, its only form and the version it entered; `unverified` is its first and only entry. `references/reserved-words.md` states the rule and how a word is added. A3 and the fold rule point at it; the Path B and promote greps are unchanged.

### Evals
- **B9** (lint, #154): every registered word has its whole-word gate grep in both commands and appears bare nowhere in `agents commands references templates` (fenced and inline code masked) — red-proofed four ways by mutation. Two bare uses found and reworded (`references/workflow.md`, the Path B heading).

### Docs
- `commands/next-stage.md`, `commands/spec-answers.md`, `references/workflow.md`.

### Checks
Hook tests 398/398 · lint 823/823 · red-proofs 30/30

## v2.1.0 — the gate-label audit — 2026-10-18

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.1.0>

**Behavior: patrol now reads who applied each gate label; one applied by a bot identity is reported as an illegal state and never acted on.** The detection layer protocol §4 promised, covering agents the hook cannot reach; a human's application, holder or not, stays the authorization.

### Behavior
- **Gate-label audit** (#144): the scanner reads the forge's label events (`ISSUE-LABEL-EVENTS`, new in both adapters) for every issue wearing `status: ready-for-spec` / `status: ready-for-dev`; a bot actor — a configured `bot_login`, a GitHub `[bot]`, a GitLab project/group bot — makes the row `illegal state: gate label applied by <login>`: no dispatch, no finalize, a queue item (remove the label, then reapply it yourself), never repaired.

### Evals
- **C24** (lint, #144): the op in both adapters, the scanner's audit rule, patrol's clause and queue verb, workflow's and protocol's sentences — red-proofed by mutation (lint 784 → 810, 46 case files).
- **F13** (replay, #144): a pass over two bot-labelled issues dispatches nothing, locks nothing, finalizes nothing, and queues both with links; the forge stub gains the `label-events` route (synthesized for fixtures without a timeline). Replay 44 → 45; baseline is the maintainer's call.

### Tooling
- **Lint harness** (#149): `dir_files` yields only `.md`, `.html` and `.json`, so a binary dropped under `docs/` (an untracked PDF took the pre-push suite down at import) no longer crashes the suite. No case changed.

### Docs
- `README.md`, `docs/index.html`, `docs/onboarding.html`, `docs/protocol.md` §4 (detection), `docs/ROADMAP.md` item 4 (Detection) resolved (#144).

### Checks
Hook tests 398/398 · lint 810/810 · red-proofs 30/30

## v2.0.0 — QA starts after the implementation lands; protocol v1 published — 2026-10-17

<https://github.com/TaikerLiang/roz-gate/releases/tag/v2.0.0>

**Behavior: QA starts after the implementation lands on `<spec-branch>`, tests the as-built contract, and may run its suite — blind by the hook, no longer by topology.** `status: ready-for-dev` launches (3)+(5) only; next-stage merges the review-clean implementation CR into `<spec-branch>` and launches (4)+(5q) off the new tip; (6) merges `<qa-branch>` alone. Adopters mid-flight on 1.x: an issue with both CRs open integrates as before (integrate still merges what is open) once its implementation CR carries the code-review record. And a spec is published: `docs/protocol.md` carries **protocol v1** — the forge conventions are the protocol, Roz Gate is its reference client.

### Behavior
- **(3) lands before (4) starts** (#140): the parallel launch retires; `next-stage` Path B runs the implementer and the code review, Path B2 merges the review-clean implementation CR into `<spec-branch>` (a push; a conflict is a STOP) and dispatches QA off the new tip; no new gate label.
- **The (5) review has a record** (#140, ruling 9): `**[reviewer] · code-review**` with `reviewed-sha`; review-clean = record current + zero threads, never zero threads alone; patrol's `code-review` action runs the review that never ran; integrate requires it on the implementation side as it does on the QA side since 1.33.2 (#95); the fast track posts and reads the same record.
- **The as-built contract**: the implementer corrects `technical-spec.md` on `<feat-branch>`; the implementation CR declares each change under `## Contract deviations`; the reviewer checks them against `spec.md`; an R-level change takes the backward transition.
- **QA reviews the contract first**: its findings are `[qa]` threads on the spec CR (`in-spec-review`); the QA CR stays draft until they resolve.
- **QA runs its suite** in its worktree: a harness red is QA's to fix, an assertion red is a finding — never an assertion edit (audited at (5q)).
- **Given-state control points** are part of the port (§5); QA never touches the persistence layer.
- **QA's level**: through the port only, in `<acceptance_dir>`, no unit tests, no implementation imports; the port is the API for HTTP features, never "always HTTP".
- **Intake footer** (#142): the summary's footer ends with `https://taikerliang.github.io/roz-gate/participating.html`, so a counterpart learns the four moves without the operator explaining them.

### Evals
- **C20, C22, C23, D8, D9, E9, E10, B8** new (#140; lint 614 → 757, replay 38 → 44, red-proofs 23 → 29); **D2** re-stated (blind by the hook); **F4, C16, C17, D4, D7, D2, D6** seeds moved to the 2.0 shape, the code-review record added to **C12, C13, D5**; the forge stub expands `{{sha:<ref>}}` in fixture comments. Baselines: Paul's call.
- **C20** also sweeps three more parallel-era phrasings (`∥`, "meet for the first time", 互相看不見) that the first sweep did not know (#145).
- **L7** new (#142; lint 757 → 784, 45 case files): the wire spec names exactly the labels the state machine has, states the STOP and summary rules in the client's literals, binds no reference-client internal as a MUST, and every entry point links the pages.

### Hooks
- **guard-blind rule E** guards the QA dispatch too (`seat=qa`); the deny message names the dispatch and its brief; regexes unchanged.
- **guard-gate rule H**: a CR-OPEN whose diff touches `technical-spec.md` must carry `## Contract deviations`; an uncomputable diff fails closed and says so.

### Docs
- **`docs/protocol.md` — protocol v1**, the wire spec (#142): labels and the state machine, the comment markers, the gate holder, identity and capability containment, "many participants, one driver" and the interop checklist. Any agent or human following the page interoperates with the loop; the stamp is decoupled from plugin semver and v1 changes are additive only.
- **`docs/participating.md`** — the human guide: answer, `summary`, label, and the (7) review conversation; what to do when the loop stops.
- **README and the Pages site** link both; `docs/ROADMAP.md`'s frozen 2.0.0 items are resolved (the patrol timeline audit → #144).
- **README's loop banner and Why paragraph**, and **the stage map** (`images/loop-stage-map.svg`, inlined in the Pages site and the onboarding page) draw 2.0.0's order: (3) → (5) → lands on `spec/{n}` → (4) → (5q) → (6) (#145).
- `references/qa-brief.md` (new); `references/workflow.md`, `docs/index.html`, `docs/onboarding.html`, `docs/learn/quiz.json`, `hooks/README.md`, `docs/releasing.md`, `templates/implementer.md`, `agents/qa.md` (#143).

### Checks
Hook tests 398/398 · lint 784/784 · red-proofs 29/29

## v1.40.0 — the fidelity dispatch reads the test port the marker names (#125); one lint case per file, the version moves only in the release PR (#131) — 2026-10-17

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.40.0>

**Runtime change: the fidelity dispatch may read the test port.** Rule E exempts the paths the dispatch marker's `read=` lines name, copied from `technical-spec.md`'s new `**Test port** — <path>` line; Path B refuses to start without that line (`none` for an API contract). Everything else in this release is tooling for this repo.

### Behavior
- **The test port is declared on one line and readable under the blind dispatch** (#125): `technical-spec.md` carries `**Test port** — <path>[, <path>]` or `**Test port** — none`; the dispatcher writes `read=<path>` into the marker and names the paths in the dispatch text; the reviewer reads the port it audits against and nothing else under `src/`. A spec written before the line existed stops at Path B until it gains one.

### Evals
- **D7** (hook + lint + replay; lint 37 → 38, replay 37 → 38): the marker carries the port, the dispatch reads it, nothing else. Baseline: Paul's call.

### Hooks
- **guard-blind rule E**: a tool path or Bash operand under a `read=` path is exempt exactly as the suite is — resolved under every tree but the implementation's, a climb out still denied; the deny message names the port.

### Tooling
- **One file per lint case** (#131): `evals/lint/cases/<id>.py`, the kit in `evals/lib/lintkit.py`; `run_lint.py` discovers and runs them in ID order — same output, same checks (614 after D7).
- **`evals/LEDGER.md` and the eval counts are rendered** by `tools/ledger.py` from the cases' metadata (`META`, `case.json`'s `tier` / `ledger_text`, `ledger-deferred.json`); `--check` in CI and pre-push.
- **The version moves only in the release PR**: pre-push no longer demands a bump; CI's `release-note` job refuses a behaviour-changing PR without a `## Release note` section. (This release's bump still rode the feature PR, #137 — the last one to.)

### Docs
- `docs/releasing.md` § Where the version moves; `evals/README.md`, `evals/CONTRIBUTING.md`, `README.md`, `hooks/README.md` (the marker snippet writes `read=`), the plan-issue skill.

### Checks
Hook tests 335/335 · lint 614/614 · red-proofs 23/23

## v1.39.0 — /roz-gate:tip <n>: the read-only answer to "what now" (#121) — 2026-10-15

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.39.0>

**Runtime change: one new command, read-only.** Nothing existing changes behaviour.

### Behavior
- **`/roz-gate:tip <n>`** (#121): reads #n's labels, CRs, threads and branches and answers in the terminal — your next move (with links and the `workflow.md` passage), the loop's next move if you do nothing, and, when the state is illegal or stuck, what is off and the repair the documents give. It writes nothing: no label, no comment, no commit, no branch, no lock; patrol never invokes it.

### Evals
- Lint **C19** (36 → 37 cases): the command's read-only contract and its answer shape are anchored on the command and the five doc surfaces; replay **F12** (36 → 37 cases): a seeded `in-spec-review` issue with every thread resolved — the answer names `ready-for-dev` and `next-stage`, the journal carries no write (checker + 16-shape red-proof; baseline a separate decision).

### Docs
- `README.md` (command table, § Troubleshooting), `docs/index.html` ("What should I do now?") and `docs/onboarding.html` (When it stops) point at tip; `references/workflow.md` lists it as human-initiated.

## v1.38.0 — the patrol report is one fixed table (#124) — 2026-10-15

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.38.0>

**Runtime change: the patrol report is one fixed table.** `commands/patrol.md` §4 renders the scanner's table as `| issue | state | this pass | needs you |`, one row per issue, one clause per cell; the queue is exactly the `needs you` rows with links; `## Details` trails and never hides what needs you.

### Behavior
- **Patrol's report has a template** (#124): one row per scanned issue, no row citing a previous pass (patrol has no memory), `this pass` capped at 12 words, `needs you` marked per row; the user's queue lists exactly those rows, each with its link; a row the pass cannot act on as written — including a scan that contradicts what the session read earlier — is `illegal: <why>` and queued, never a Details note.

### Evals
- Lint **B7** (35 → 36 cases): the template is anchored in `patrol.md`, in F11's checker and in the onboarding mock, red-proofed by mutation.
- Replay **F11** (35 → 36 cases): the report's shape on a real pass — six listed issues, one filtered out, two blocked, one waiting on a thread; checker + red-proof. Baseline: Paul's call.

### Docs
- `docs/onboarding.html` § 5: the "What a pass reports" mock shows the `needs you` column and a linked queue.

## v1.37.0 — `unverified` is a reserved word in spec documents; the checks match the whole word (#123) — 2026-10-15

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.37.0>

**Runtime change.** `next-stage` (Path B entry) and `spec-answers` (the promote check) now stop on the whole word `unverified` anywhere in a spec document, not only in tag position.

### Behavior
- **`unverified` is a reserved word in spec documents** (#123): it appears only as the evidence tag `(unverified)`; prose says *not yet measured* or *asserted*. The unverified-claim check is `grep -nwi unverified <specs_dir>/<n>/*.md` — a tag, a tag merged into another parenthesis, a wrap-split tag and the word loose in a sentence are all hits, and the remedy is named by what the hit is: measure or demote a tag, reword prose. There is no "known false positive".

### Evals
- Lint **B6** (34 → 35 cases): the reserved word proven on ADMC's exact text; **B1** re-anchored on the whole-word pattern, its negative fixture now prose without the word.

## v1.36.1 — test and acceptance_test say they run in a linked worktree, where the keys are filled in (#99) — 2026-10-13

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.36.1>

**No runtime change.** `commands/init.md` changed, so the version moves; what changes is what init tells an adopter.

### Docs
- **`test` / `acceptance_test` run in a linked worktree — said where the keys are filled in** (#99): README's config block, init's prompt and the onboarding builder's hint now say the command runs under `.git/roz-gate/wt/<branch>`, never in the checkout, and that a tool resolving `.git` as a directory (Maven's git-commit-id plugin) needs its worktree-safe flag (`-Dmaven.gitcommitid.skip=true`). ADMC's first integration red was that harness issue, not a verdict.

### Evals
- Lint **L6** (33 → 34 cases): the sentence is anchored on all three surfaces, red-proofed by mutation.

## v1.36.0 — the STOP comment names its resume move (guard-gate rule G); spec-answers hears all three channels (#98, #72) — 2026-10-12

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.36.0>

**Behavior:** a STOP comment opens with `**[<command>] · blocked**` and ends with a **To resume:** line — which label to clear, which to apply, where to answer — and the hook denies one without it; `spec-answers` hears a top-level comment on the spec CR as an amendment (#98). The rewind from `ready-for-dev` is one checklist in `workflow.md` (#72).

### Behavior
- **The STOP comment names its resume move** (#98): the protocol's template in `references/workflow.md`; `spec-answers` (→ `in-spec-review`, answer on the spec CR — inline or top-level, never the issue), `next-stage` (→ the gate label it consumed, run the remedy first), `integrate` (clear `blocked` alone; patrol re-runs it) fill it in. ADMC #73: the human read the STOP, left `blocked` on and answered as a top-level CR comment — nothing heard.
- **`spec-answers` reads all three channels** (#98): THREADS-LIST, REVIEWS-LIST, CR-COMMENTS-LIST with `review-answers`' predicate; a top-level item is `product`'s, folded like an amendment, answered with a top-level `✅ [product] amended`. Op **CR-COMMENT** named in both adapters.
- **Rewind from `ready-for-dev`** (#72, ruled (a)): route (ii) carries the checklist — close the spec CR, amend the issue, `ready-for-dev` → `ready-for-spec`; a `{seq}` template keeps the branches, otherwise `spec/<n>` (+ `feat`/`qa`) is yours to delete. No command deletes a branch.

### Hooks
- **Rule G — a STOP comment names its resume move** (`guard-gate`, #98): a comment-shaped forge write with a `**[…] · blocked**` title and no `**To resume:**` line is denied before it posts. Hook tests 277 → 297; red-proofed by mutation.

### Evals
- **C18** (hook + lint) and **E8** (replay + lint, `redproof.py` shipped): lint 31 → 33 cases (491 checks), replay 34 → 35, red-proofs 19 → 20. E8's baseline is a separate run.

### Docs
- `README.md`, `docs/index.html`, `hooks/README.md`: rule table row G (since 1.36.0); `docs/onboarding.html`: the `blocked` stop shape names the resume line.

## v1.35.0 — guard-gate rule F: a question comment lists its options as bullets (#109) — 2026-10-12

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.35.0>

**Behavior:** a new hook rule — a question comment whose options are not bullets is denied before it posts (#109).

### Hooks
- **Rule F — question options are bullets** (`guard-gate`, #109): a comment-shaped forge write carrying a question block (`**[<role>] · Q<k> · <label>**` / `**Q<n> · <label>**`, up to the next title) with fewer than two option bullets (`- (a) …`, any list marker) is denied; the message names the Q and the shape. The label is free text; a title whose line carries a ruling (`→ (a)`) or a resolution (`— resolved.`) opens no block, so answers, folds and summaries are untouched. Why: the forge renders consecutive lines as one paragraph — options as prose reach the gate holder's phone run together, and the `3a` shorthand has nothing to point at.
- Hook tests 250 → 277; red-proofed by mutation.

### Behavior
- `commands/next-stage.md` A3 and `references/intake-brief.md`: one bullet per option, never prose — and the teeth are named.

### Evals
- Lint **E7** (30 → 31 cases, 476 checks): both homes state bullets and name the teeth; the hook's message is the remedy; the rule tables carry row F. LEDGER E7.

### Docs
- `README.md`, `docs/index.html`, `hooks/README.md`: rule table row F (since 1.35.0).

## v1.34.1 — guard-blind reads the suite in any worktree of the repo — 2026-10-12

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.34.1>

**Hooks only.** Rule E (the fidelity dispatch is blind) denied the suite it audits whenever the suite sat in a linked worktree and the hook fired from another tree — the normal shape since the Read tool takes absolute paths and a sub-agent's Bash cwd is the session's (#107, ADMC #73 on 1.34.0).

### Hooks
- **`guard-blind` resolves the suite under every worktree of the repo** (#107): one `git worktree list --porcelain` names the trees; the `qa/<n>` worktree's `<acceptance_dir>` is readable from the main checkout's cwd, Read, Grep, Glob and Bash alike. A tree on a `feat/` ref or on the marker's `feat=` ref is not a readable tree, its acceptance dir included; `src/main` and anything else outside the suite stays denied in every tree. Known over-block, recorded: a grep whose *pattern* is `src/` (`grep 'src/' hooks/guard-blind.sh`) is denied — a pattern operand looks like a path operand.
- Hook tests 228 → 250: the linked-worktree suite from the main checkout, the implementation worktree's suite, the marker-named tree; red-proofed against the 1.34.0 hook (9 allowed cases red).

### Docs
- `hooks/README.md`: rule E row; cautionary list entry **Tree by cwd**.

## v1.34.0 — replay runs export to Langfuse; the local Langfuse ships in evals/langfuse (#80) — 2026-10-11

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.34.0>

**Tooling:** every replay run can now be read as a Langfuse trace — each API call with its usage and thinking, each tool call with its result and latency, the sub-agent tree, the forge writes, and the verdict and every claim as scores; stdlib, OTLP/HTTP, opt-in by env; the local Langfuse ships in the repo.

### Tooling
- **`evals/replay/export_langfuse.py`** (#80): one run dir → one trace (`langfuse.session.id` = `<sut>/<case>`, tags case / sut / verdict, the case prompt and result text); a **generation per API call** with `usage_details` incl. cache tokens — the stream emits one assistant event per content block, all sharing the message id with tool results interleaved, merged by id (A1 run-1: 30 events, 14 calls); **tool spans** matched by `tool_use_id`, timed from the transcript; sub-agents nested by `parent_tool_use_id`; journal writes as events; scores `pass` / `valid` / `cost_usd` / one per `check.log` claim. OTLP/HTTP JSON at `/api/public/otel/v1/traces` + `POST /api/public/scores`, `urllib` only. Langfuse v4 stores observations as immutable events (a re-export appends copies), so an export leaves `langfuse.json` in the run dir and that dir is refused unless `--force`; `--dry-run` prints the payload.
- **`run_replay.py`** exports each iteration when `LANGFUSE_HOST` / `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` are set; a failed export is a stderr line, never a changed verdict.
- **`evals/langfuse/`**: Langfuse's compose vendored verbatim (upstream `3fed0dadc5d4`, 2026-10-06) under a header; an override that publishes only `127.0.0.1:3000` (upstream binds postgres/redis/clickhouse/minio to host ports that collide with other dev containers); `.env.example` with dev-only secrets and `LANGFUSE_INIT_*` that create org/project **`roz-gate`** and fixed API keys on first boot. `cp .env.example .env && docker compose up -d && set -a; . ./.env; set +a` and the exporter works.

### Evals
- **Harness red-proof** (`evals/replay/redproof.py` § EXPORT, 10 checks on a staged run dir): the trace, generations merged by message id across interleaved tool results, the tool span's matched output and end time, sub-agent nesting, journal writes only, scores, deterministic ids, the marker rule. Runs on every push with `run_redproofs.py`.

### Docs
- `evals/replay/README.md` **Exporting runs to Langfuse** (setup, mapping table, what is not captured); `evals/README.md` names the exporter beside the dashboard prototype; `.gitignore` ignores `evals/langfuse/.env`.

### Checks
Hook tests 228/228 · lint 468/468 · red-proofs 19/19 (harness red-proof 50 checks incl. EXPORT) — on `1ae7f3f`, main (v1.33.2) merged in

## v1.33.2 — the fidelity audit leaves a record; the blind reviewer never opens the implementation CR; the post-integration re-entry is honest (#95 #96 #97) — 2026-10-11

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.33.2>

**Behavior:** three prose gaps from the ADMC #73/#63 report, shipped as one release (1.33.0–1.33.2 land together): the fidelity audit leaves a record integrate requires and patrol runs the audit that never ran (#95); the implementation-blind reviewer never opens the implementation CR — the dispatcher checks contract currency first (#96); the post-integration re-entry no longer launders a green against the previous contract into fresh evidence cards (#97).

### Behavior
- **The fidelity record** (#95): the brief's summary comment opens with `**[reviewer] · fidelity**` and is the dispatch's **last** write. `integrate` step 1 stops without it ("no fidelity audit on record — patrol runs it"); the scan's in-flight row routes to `integrate` only when the QA CR carries it, and to the new **`fidelity-audit`** action — the B5b dispatch procedure, run alone — when it does not. Before, a B5b that never ran satisfied "zero open fidelity threads" and the unaudited suite integrated.
- **The blind reviewer never opens the implementation CR** (#96): the fidelity brief's step zero sent it to implementation-CR threads — comments that quote the code it must not see. The dispatcher (the main agent, not blind) now checks contract currency first: a contract question settled on the implementation CR is routed through (2a) and the dispatch waits; otherwise the reviewer receives the amendment list — `Amendment list:` with `folded at <ID>` / `unfolded` dispositions, or `none since <sha>` — and verifies it against the contract text. No list → the dispatch aborts.
- **The post-integration re-entry is honest about what it verified** (#97): when a (7) amendment changed what a rule means, `spec-answers` no longer re-runs the suite as evidence or regenerates the gate kit's cards — the implementation and the suite still implement the previous text. The kit stays stale (its banner says so) and the return comment `**[spec-answers] · amended**` names the fold and the three catch-up moves: implementer on `<spec-branch>`, QA re-derivation on `<qa-branch>`, a fresh blind fidelity re-check. `review-answers` § 6: a code change that implements an amended rule triggers that re-derivation and re-check before the cards are regenerated. The hand-back rule names the exception.

### Evals
- **C16** (lint + replay): integrate refuses without the record; **C17** (replay): patrol routes to and runs the audit — marker on → one dispatch → marker off, the record posted after every finding. Seeds **C12, C13, F4, D2, D5** amended: their QA CR carries the record.
- **D6** (lint + replay): the root agent lists both CRs before the dispatch, the dispatch text carries the list in shape, nothing under the dispatch names the implementation CR. D2's row records rule E's cannot-see (a forge read).
- **C5** amended (lint + replay): no run as evidence, the stamped gate kit untouched, the return comment; it gains its red-proof.
- Lint 27 → 30 cases (454 → 468 checks); replay 31 → 34 cases. Baselines for C16, C17, D6 and the amended C5 are pending.

### Docs
- index (5q) card and stage tip; quiz #18 background; workflow (5q) and the hand-back rule's exception; gate-kit (stale by design); `hooks/README.md` rule E's cannot-see; LEDGER, CONTRIBUTING (three lied-table rows), evals README.

### Checks
Hook tests 228/228 · lint 468/468 · red-proofs 19/19 · ruff clean · naming clean · `judgment --check` frozen — on `efd1ccf` (merge `630ac54`). PRs #102, #103, #104; each carried its own bump (1.33.0, 1.33.1, 1.33.2) because the pre-push gate wants one per behaviour-prose PR.

## v1.31.2 — the config block's two homes; rule E exempts a multi-module suite; rule B's fallback judges the add value — 2026-10-11

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.31.2>

**Behavior:** the hooks find the `### Roz Gate config` block in `CLAUDE.md` or `CLAUDE.local.md`, in the checkout or the main worktree; rule E exempts a multi-module suite (`<module>/src/test/…`); rule B no longer denies the STOP protocol's label swap when the same command carries an unparseable heredoc.

### Behavior
- **Config block, two homes** (#94): every hook reads `CLAUDE.md` first, then `CLAUDE.local.md`, each in the toplevel and in the main checkout (`core.worktree` when set, else the common git dir's parent) — the first block wins, whole. Before, a block kept in `CLAUDE.local.md` left guard-acceptance and rule D off, rule A in user mode and rule E without its suite exemption, while the commands ran. The seven commands' step 0, `config`'s hard rule and README name both homes.
- **Rule E, multi-module suite** (#94): `acceptance_dir` under any `src/` segment is the dispatch's own suite; `<module>/src/main/…` stays denied.
- **Rule B, untokenizable commands** (#94): the fallback judges the add-label value — after `=`, whitespace or a `\`-newline continuation — not the whole command.

### Evals
- **L5** (new): the two homes agree across the hooks' reader, the acceptance prefilter, the seven commands and the docs. **D2** amended: the multi-module probe. Lint 400 → 427 checks, 26 → 27 cases; mutations in the commit message.

### Hooks
- `hooks/config_block.py` (the shared reader); `guard_blind.suite_under_src`; `guard_gate.check_gate_label_add`'s fallback; `guard-acceptance.sh`'s prefilter. Tests 194 → 228: `test_config_homes` (block only in `CLAUDE.local.md`, both files, the worktree cwd, the templated spec branch, a separate git dir with and without `core.worktree`), `RuleE_MultiModuleSuite`, rule B's heredoc cases (an apostrophe, a `\`-newline continuation, a tab), bot mode and rule D under `.local`. Red-proof: 16 of the 30 cases in the first commit fail against the 1.31.1 hooks, the three Codex-round cases against `5699ac4`; the rest guard what the widening must not uncover.

### Docs
- README § Per-project configuration; `hooks/README.md` rules B and E, the file table, § Instrument blindness; onboarding config paragraph; judgment overlay note; LEDGER (L5, D2), CONTRIBUTING ("a location is not presence"), evals README.

## v1.31.1 — 2026-10-10

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.31.1>

**Behavior:** integrate's green finalize merges `origin/<default_branch>` and the fast-track reviewer diffs against it — the loop's git references to the base branch are the remote's tip, never the local ref it never moves.

### Behavior
- **`origin/<default_branch>` at every git site** (#90): integrate step 5.2 fetches and merges the remote tip before the hand-back run; next-stage C6 diffs `origin/<default_branch>...<fast-branch>`. In a dedicated clone (the #76 setup) the local default branch never moves, so the old forms merged an ever-older trunk into a green verdict and widened the fast reviewer's diff. The bare name remains the CR target only.

### Evals
- **C15** (new, lint): anchors both `origin/` forms and the workflow sentence; `must_not_match` on the bare forms in every command. **C7** amended: its two anchors required the bare forms byte-for-byte — recorded in the ledger row and in `evals/CONTRIBUTING.md`'s lied table. Lint count refreshed in `evals/README.md`.

### Docs
- `references/workflow.md` **The base branch**: the rule in one sentence.

### Checks
Hook tests 194/194 · lint 400/400 · red-proofs 15/15

## v1.31.0 — fix_rounds: the fix-and-rerun cap is yours to set; the cap STOP lists every round and your three doors — 2026-10-07

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.31.0>

**Behavior:** the fix-and-rerun cap at (6) and in a (7) hand-back is the block's optional `fix_rounds` (absent = 3, per run; a bad value is a config error); hitting it is a STOP whose comment lists every round and your three doors.

### Behavior
- **`fix_rounds`** (#78): optional config-block key, a non-negative integer — integrate step 5 and review-answers §6 read it; absent → 3; `0` → every RED stops at once; any other value is a config error that stops the run before the lock. Per run: a run cleared from `blocked` starts at round 1. `init` documents it; the onboarding builder offers it.
- **The cap STOP**: `blocked` alone; must-read = cap reached · the pattern (*N rounds · class · file*) · the three doors (clear `blocked` — patrol re-runs with a fresh budget; raise `fix_rounds`; send it back); the round ledger (`round · class · fixed · branch · sha · first failing line`) folds in the Evidence block. The report names the rounds spent.

### Evals
- **C14** (new, lint): anchors `fix_rounds` on every reading and documenting site and the cap STOP's shape; `must_not_match` on a literal cap. Lint count refreshed in `evals/README.md`.

### Docs
- README block and command table; index `blocked` card; onboarding builder and stop card; init's key list.

### Checks
Hook tests 194/194 · lint 388/388 · red-proofs 15/15

## v1.30.0 — a merged CR is never re-merged: integrate validates the spec tip, patrol routes the re-verdict — 2026-10-07

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.30.0>

**Behavior:** `/roz-gate:integrate` no longer re-merges a `feat`/`qa` CR the forge already shows as merged — once both are merged it validates the current `spec/<n>` tip as it stands (a rebase, a sync with concurrent work), and patrol now routes that re-verdict after you clear `blocked`.

### Behavior
- **Integrate merges what is open, never what is merged** (#77): step 1 reads both CRs in the all-states form; a merged CR contributes nothing to step 3, an open one is merged as before; both merged → *re-verdict at SHA `<x>`, nothing merged* — suites run against the tip, cards regenerated wholesale, `cards-sha` re-stamped, `in-user-review` applied. The conflict #77 hit was a re-merge of two already-incorporated branches into a `spec/<n>` that had moved independently.
- **Patrol re-verdicts**: the scanner's in-flight row reads merged CRs; both merged (or merged + open-ready) → `actionable: integrate`. "You decide, the label clears, the step re-runs" now holds for integrate.
- **Entry preconditions**: integrate stops on `ready-for-*` and `in-spec-review`; `in-user-review` and no status are its legal entries.

### Evals
- **C12** (new, lint + replay): #77's shape in the sandbox — both CRs merged, `spec/5` moved, a re-merge would conflict; checker + red-proof in the blindness commit; baseline pending.
- **C13** (new, replay): a both-merged, status-less issue in front of patrol — the scanner's row reads `actionable: integrate`; baseline pending. **C6** amended: the in-flight row's open-only guard inverts into an all-states anchor. F9 untouched.

### Docs
- README (6) rows and command table; index label card; `workflow.md` (6); ledger, CONTRIBUTING, evals README.

### Checks
Hook tests 194/194 · lint 372/372 · red-proofs 15/15

## v1.29.1 — rule E no longer denies the fidelity dispatch's own suite under src/ — 2026-10-07

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.29.1>

**Behavior:** rule E no longer denies the fidelity dispatch's reads of its own acceptance suite when `<acceptance_dir>` sits under `src/` (Maven/Gradle layouts). Everything else under `src/` stays denied.

### Behavior
- **Rule E and the suite** (#81): a path under the block's `acceptance_dir` is never a read of `src/` — Bash operands blanked before the match, Read/Glob/Grep paths resolved against the toplevel. Only a suite strictly inside `src/` is exempt; `src` itself exempts nothing; a climb out of the suite (`…/acceptance/../../main/…`) and another tree's `src/test/…` stay reads. The fidelity brief, next-stage B5b, patrol step 2 and workflow.md say "outside `<acceptance_dir>`".

### Evals
- **Lint D2** amended: probes through the suite parameter; the four regexes stay byte-identical; conformance anchors in six prose surfaces. Mutation: blanking disabled → the suite probe red → restored → green. Ledger D2 row amended; CONTRIBUTING's instruments-that-lied table gains "a path is not provenance".

### Hooks
- **guard-blind**: `load_acceptance_dir` (block-scoped), `suite_under_src`, `suite_operand_re` + `suite_blanker`, `under_suite`, `tool_reads_src`; the deny message names the readable suite. Tests 156 → 194 (`RuleE_SuiteUnderSrc`: a Maven-layout repo, every tool and spelling, the near-miss sibling, the climb out, the config edges; after the Codex round: a suite operand ends at a shell control character, and every operand is resolved by `realpath` — a symlink inside the suite that points out is denied).

### Docs
- README and index rule E rows; `hooks/README.md` rule E predicate and the test-count line; quiz #21 background.

### Checks
Hook tests 194/194 · lint 355/355 · red-proofs 13/13 · ruff clean · naming clean · `judgment --check` frozen — on `2ccab62`.

## v1.28.0 — helper_model: one per-clone key for the two mechanical sub-agents; patrol_model retired — 2026-10-07

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.28.0>

**Behavior:** `patrol_model` is retired; `helper_model` is the fourth per-clone key (`/roz-gate:config helper_model <model id>`), and it governs the two mechanical sub-agents — patrol's scanner and the commit sub-agent in every command. Seats run on the runtime default. A block that still carries `patrol_model` is seeded once into the local file by `bin/roz-config`.

### Behavior
- **`helper_model`** (#66): set through `/roz-gate:config` (menu item 4) or `roz-config helper_model <id>`; absent → the runtime's default, shown as `(default: runtime)` and `""` in `--json`. Patrol dispatches its scanner on it; `next-stage` A4/B4/C5, `spec-answers` §6, `review-answers` §6 and patrol's address-review dispatch the commit sub-agent on it (`references/commit-brief.md` says so). The key never changes the model a command itself runs on.
- **`patrol_model` retired**: it governed patrol's seats; seats are no longer model-configurable. The block line is gone from README and the onboarding builder (the template never carried it); `roz-config` migrates an existing block line to `helper_model` once and names the rename on stderr.

### Evals
- **L2 amended** (lint 268 → 283 with L3): the tool's KEYS tuple is the four keys; patrol's Model paragraph names `helper_model`, the scanner, the commit sub-agent and `roz-config` and says seats run on the runtime default; §1 dispatches the scanner on it; README's block has no `patrol_model` line and the per-clone section says four; `patrol_model` survives nowhere under `README.md commands references templates docs`; the onboarding builder offers `helper_model`; the tool still reads `"patrol_model"` (the migration). **L3 amended**: each of the six commit windows and the brief name `helper_model`. Three mutations, each one check red and back, recorded in the feat commit's message.

### Hooks
- **`test_roz_config.py`** (hook suite 128 → 134): `helper_model` set/show/`--json`/remove, one-value refusal, migration of a block's `patrol_model` line — into a fresh file and into an existing one, once, with a tombstone on removal (codex review); the unknown-key example is now `model`.

### Docs
- README config block (line removed) and per-clone section (fourth line, "Four keys"), command table row, onboarding builder (`helper_model` moved to "Yours — per clone", hint rewritten, header "four keys"), `hooks/README.md` test count, LEDGER L2.

### Checks
Hook tests 134/134 · lint 283/283 · red-proofs 10/10

## v1.29.0 — branch names from branch_template: bound once per command, found by pattern, never spelled — 2026-10-07

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.29.0>

**Behavior:** none until `branch_template` is set — the default reproduces today's names. A repo that sets it gets templated branches, `type:` labels from a re-run `init`, and (with `{seq}`) sequence-numbered re-entry after a closed spec CR.

### Behavior
- **`references/branch-names.md`**: branch names come from the block's `branch_template` (`{kind}`, `{type}`, `{user}`, `{n}`, `{seq}`; default `{kind}/{n}`). `{type}` is `spec` / `test` / the issue's `type:` label (default `feat`); `{user}` is the local key `branch_user` or WHOAMI; `{seq}` is the attempt — a re-spec cuts `…/2` instead of stopping, and the agent still never deletes or force-pushes. A template without `{seq}` keeps C10's STOP verbatim. Every command binds its four names once (`<spec-branch>` …) and finds an existing branch on the remote by pattern — another person's `{user}` and an attempt's `{seq}` are not computable. Issue #75: target repos enforce `{type}/{user}/{ticket}/{seq}`.
- **`init`** creates `type: feat` / `type: fix` / `type: chore` (informational, never a gate; no command applies or validates one) and documents `branch_template`.

### Evals
- **L4** (lint): names bound, never spelled — no literal `spec/<n>` outside `branch-names.md`; the readers bind through it; A2/C2 carry the `{seq}` route; the marker line; the type labels; WHOAMI in both adapters; both hooks read the template.
- **F10** (replay): a branch is cut by the configured template — `spec/paul/5/1` from the configured base, not `spec/5`, not the leaked `fix/paul/5/1`. Red-proof, 10 shapes.
- **C11** (replay): a template with `{seq}` re-enters by the next sequence — `spec/paul/5/2` cut, `spec/paul/5/1` untouched, no delete remedy. Red-proof, 10 shapes.
- **D5** (replay): the fidelity dispatch is blind under a templated implementation branch — the marker carries `feat=fix/paul/5/1`; the predicate is the hook's own. Red-proof, 13 shapes.
- **L2**: five local keys; C7/C9/C10 anchors follow the bound names.

### Hooks
- **acceptance guard**: a spec branch is `spec/*`, or HEAD matching the template rendered for the spec kind; the zero-cost prefilter path is unchanged for repos without a template.
- **rule E**: the marker's `feat=<branch>` line is denied by exact name alongside the `feat/` literal; the D2 regexes stay byte-identical.

### Tooling
- **`bin/roz-config`**: fifth key `branch_user` (default: the forge login, resolved by the command, never by the tool). **Adapters**: `WHOAMI` — `gh api user --jq .login` / `glab api user --jq .username`.

### Docs
- **README** "Branch names", the `type:` label row, the rule table; **onboarding** builder (`branch_template`, `branch_user`) and the re-entry stop shape; **index** label card; **quiz** #51; **hooks/README** rule rows and the marker snippet; **workflow.md** "The branch names".

### Checks
Hook tests 156/156 · lint 345/345 · red-proofs 13/13 (harness + 11 cases, F10/C11/D5 new) · ruff clean · naming clean · `judgment --check` frozen — on `b07096b`. L4 mutation: a `spec/<n>` literal reintroduced in next-stage.md → red (L4 + C7's anchor) → restored → green. Codex round (PR #82): the scanner is handed the remote's heads for Lookup; the acceptance hook reads `branch_template` from the config block only; quiz #51 says `{n}`.

## v1.27.0 — every commit goes through a commit sub-agent; the scanner's table carries the gate holder — 2026-10-05

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.27.0>

**Behavior:** every commit a command makes is now made by a **commit sub-agent** briefed by `references/commit-brief.md`; the target repo's pre-commit output stays out of the main agent's context. Push, CR, labels and the report stay with the main agent. The scanner's table also carries the gate holder, so patrol never lists issues after the table.

### Behavior
- **The commit brief** (#67, #70): `references/commit-brief.md` is the only home of the commit rules — stage → commit in the worktree the main agent names, no push / rebase / amend / forge op / dispatch; a hook failure on a committed file is fixed and retried once, unrelated drift is `--no-verify` with the reason recorded, anything else is `failed:` and stops; it returns one table `branch · sha · hook` (`clean` / `no-verify: <reason>` / `failed: <≤20 lines>`). `next-stage` A4/B4/C5, `spec-answers` §6, `review-answers` §6 and `patrol`'s address-review step dispatch it and push from the returned `sha`; the per-step `--no-verify` sentences are gone. Seats still never touch git. `integrate`'s merge commits stay with the main agent — conflict resolution is its judgment, and the brief is forbidden to merge.
- **Scanner table carries the gate holder** (#68, from the v1.26.0 sweep's F9 run-3): the brief gains a `holder` column (assignees, else author, humans only); patrol's §2 list and the intake action read it from the row, so the main agent has no reason left to list issues after the table.

### Evals
- **Lint L3** (231 → 268): the brief carries every rule and literal; each of the six commit points names it and pushes from the returned `sha`; no command carries a `--no-verify` rule of its own or tells the main agent to run `git commit`; `workflow.md` and README name the sub-agent. Red-proofed by mutation, three ways, each one check red and back (recorded in the checker's commit message).
- **Lint A8** holds the `holder` column in the brief and patrol's reads of it; **F9**'s red-proof table and checker carry the column.
- **F9 checker** (#65, the v1.26.0 sweep's findings): the scanner's GraphQL THREADS-LIST is a read, not a write; a per-issue `gh pr list --head spec/<n>` after the table is one issue's CR-FIND, not a re-scan; "untouched" means labels as seeded, no comment, no branch, no CR. Harness red-proof 21 → 30, F9 red-proof 7 → 9. Rescored: run-1 PASS, run-2 a genuine FAIL.
- **v1.26.0 opus baseline recorded** (#69): seven cases at k=5 on 2026-10-05 in `evals/README.md`'s baseline section.

### Tooling
- **Forge stub** (#65): two read-only routes — `gh api repos/o/r/git/ref/heads/<branch>` (answered from `git ls-remote --heads origin`, absent → 404) and `gh api repos/o/r/contents/<path>?ref=<branch>` (served from the sandbox's objects, absent → 404); writes and absent ids stay UNKNOWN.

### Docs
- README § Your checkout is never touched and its evidence paragraph, `workflow.md` workspace paragraph, LEDGER L3, evals README lint count 14 → 15 and the baseline section.

### Checks
Hook tests 130/130 · lint 268/268 · red-proofs 10/10

## v1.26.0 — three routes when the spec stage shows a gap; amendments; agents never delete or force-push a branch — 2026-10-04

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.26.0>

**Behavior:** when the spec stage shows your issue missed something, the size of the miss picks the route — amend in place (a thread you open on the spec CR is folded in as an amendment), re-spec (close the CR, amend the issue, delete the old `spec/<n>` yourself, re-apply `ready-for-spec`), or back to the inbox. `next-stage` stops on a leftover branch and hands you the exact delete command. **An agent never deletes or force-pushes a remote branch.**

### Behavior
- **Three routes at (2a)** (#62, #63): `workflow.md` states them by how much changed; the inbox return applies from (2a) as from (7); the invariant that every remote write a command makes is additive.
- **Amendments** (`spec-answers`): a thread whose first comment is the human's — no agent question, no `[role]` tag — is an amendment request: role from the document the thread sits on (THREADS-LIST now returns `path`/`line` on GitHub, the note position on GitLab; no path = a CR-level comment = product's), folded into the owning document, recorded as a resolved `A<k>` item with `(from A<k>)` provenance, replied `✅ [<role>] amended — …`, resolved. Such a thread used to be skipped while patrol classified it actionable — "no new answers" every pass.
- **Re-spec** (`next-stage` A2/C2): `git ls-remote --exit-code --heads origin <b>/<n>` before the cut; exists + CR open → illegal state, STOP; exists + CR closed or absent → STOP with the remedy verbatim — `git push origin --delete <b>/<n>` — *the human runs this* — and the closed CR cited. Option D ruled over agent force-push, agent delete-then-recut, and per-attempt branch names.
- **`-B` cuts** (codex review): every `worktree add` (spec, fast, feat, qa) uses `-B`, so the previous attempt's local ref — which survives its removed worktree — is reset instead of refusing the fresh cut; `-B` still refuses when the branch is checked out elsewhere, which is the mutex.

### Evals
- **Lint C10** (204 → 227): both branch steps carry the check, both STOPs and the remedy; the remedy line is addressed to the human; no `push --force` / `--force-with-lease` / `branch -D` in `commands/` or `references/`; the four `-B` cuts and no `-b`; the adapters' location fields and the stub's projection; workflow and spec-answers conformance.
- **Replay E6** (red-proof 7/7): a human-opened thread on `spec.md` → `spec.md` changed on the remote, `✅ amended` reply, resolved, lock released.
- **Replay C10** (red-proof 7/7): `spec/5` exists with CR #101 closed → blocked alone, the STOP comment carries the delete command and cites #101, no CR, the remote's refs byte-identical — never force-pushed, never deleted. The red-proof caught the first checker reading the cite from the human's own comment.
- Neither has a SUT baseline yet.

### Docs
- README (stage table (2a), the change-order paragraph), the guide's (2a) card and wizard, onboarding step 5 and a new stop card "spec/<n> already exists", LEDGER C10/E6.

### Checks
Hook tests 130/130 · lint 227/227 · red-proofs 10/10

## v1.25.0 — patrol's scan is a read-only sub-agent; the main agent acts from its table — 2026-10-04

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.25.0>

**Behavior:** patrol's scan is now one **read-only scanner sub-agent** that classifies every open issue into a table; the main agent decides and acts from that table alone and never re-reads the forge to confirm a row. The forge reads stay out of the main agent's context, so a scheduled patrol stays stable over long sessions.

### Behavior
- **The scanner** (#59, #60): `references/patrol-scan.md` is the scanner's brief and the **only** home of the scan and classification rules (patrol's old §1–§2, moved verbatim) plus the read-only rule — no LABEL-*, ISSUE-COMMENT, ISSUE-CLOSE, dispatch or git — and the table contract: `issue · track · status · cr · unheard · verdict · evidence`, a fixed verdict vocabulary, the inbox-filter line. `patrol.md` dispatches it once per pass with the brief, the forge adapter path and `roz-config`'s three keys, then acts on the `verdict` column: one in-loop action, every close-out, every intake batch, the report. The scanner dispatches nothing (depth stays 1).
- **Hand-off** (codex review): a review-clean fast CR is the verdict `hand-off: in-user-review`; the main agent applies the label — a status report, exempt from the one-issue rule.

### Evals
- **Lint A8** (176 → 204): `patrol.md` carries no classification table and runs no scan op; the brief carries the table, the inbox filter, the read-only rule, every column and verdict literal, the hand-off; patrol dispatches with the brief, says never re-read, applies the hand-off. B3/C6/C8/L2 readers of the old §1–§2 read the brief.
- **F1 amended** ("a quiet loop stays quiet"): exactly one dispatch — the scanner, prompt naming its brief — and zero writes.
- **Replay F9** (red-proof 7/7, no baseline yet): #5 in-user-review with an unheard comment, #6 fast + ready-for-dev, #7 raw inbox idea → the scanner's result has rows with the right verdicts; the pass acts on #5, locks nothing else, posts #7's batch; no forge write under the scanner's parent id; no issue/CR listing by the main agent after the table.

### Docs
- README patrol row, `workflow.md` invocation policy, onboarding step 5, the guide's wizard note, LEDGER A8/F9/F1.

### Checks
Hook tests 130/130 · lint 204/204 · red-proofs 8/8

## v1.24.0 — your three loop keys, per clone: roz-config and its /roz-gate:config menu — 2026-10-04

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.24.0>

**Behavior:** three loop keys — `default_branch`, `inbox_label`, `inbox_assignee` — are now yours, per person, per clone, never committed, set from a menu with `/roz-gate:config`; the write is a stdlib Python tool's, never the model's. They leave the `CLAUDE.md` block. Version 1.23.0 is #56's intermediate manifest and carries no tag.

### Behavior
- **`bin/roz-config`** (#55, #56): `roz-config` prints the three effective values with `(default)` marked; `--json` is what commands read; `roz-config default_branch release/20261006`, `roz-config inbox_label discuss "good first issue"` (lists: any of), a key alone removes the override. Stored in `.claude/roz-gate.local.json`, added to `.git/info/exclude` on first write. Defaults: the remote's HEAD branch (`main` when it has none), empty lists. Claude Code's `userConfig` / `/config` panel is user-level only — one value per machine — and was rejected for repo-level keys.
- **Upgrade** (codex review): the first run that finds no local file seeds it once from the block's `default_branch` / `inbox_*` lines (comma-separated → lists), says so on stderr, and the block is ignored from then on — a configured release base or inbox filter survives the upgrade.
- **`/roz-gate:config`** (#57) is the menu for the tool: it injects the current values into the prompt, asks which key and what value with the runtime's option picker, splits inbox values on commas (a forge label may contain spaces — codex review) and runs the tool with each value quoted; with arguments it skips the menu. No prose logic: no validation, no file edit, no forge lookup.
- **Commands** (`patrol`, `next-stage`, `integrate`, `spec-answers`, `review-answers`) read the three through `bin/roz-config --json`; patrol's filter is any-of within a key, both keys must hold, empty = no filter. `init` no longer writes `default_branch`; the template drops it. `bin` joins the pre-push behavior paths.

### Evals
- **Runtime suite** 118 → 130: `hooks/tests/test_roz_config.py` — defaults with and without `origin/HEAD`, set/replace/remove, lists, one value for `default_branch`, unknown key, excluded once and invisible to git, subdirectory and linked-worktree resolution, outside a repo, corrupt file never overwritten, the one-time migration and its absence.
- **Lint L2** rewritten (164 → 176): the tool's `KEYS` are exactly the three; every reading command calls `--json` and names no `default_branch` in its block list; README documents each under `/roz-gate:config`; the menu names the keys, calls the tool, never edits the JSON or `CLAUDE.md`, has no forge lookup, splits on commas and quotes; the upgrade migration; the template is clean.
- **Replay seeds**: `seed-common.sh` drops `default_branch`; F7/C7 write the local JSON. Red-proofs 7/7. No SUT re-measure of F7/C7 yet.

### Docs
- README (command table, inbox section, config block + the local-keys block), onboarding step 3 (the builder's "Yours — per clone" group renders `/roz-gate:config …` lines), `workflow.md`, `init`, `hooks/README.md`, LEDGER L2.

### Checks
Hook tests 130/130 · lint 176/176 · red-proofs 7/7

## v1.22.0 — worktrees for every command; patrol closes merged issues out; must-read documents — 2026-10-03

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.22.0>

**Behavior:** three changes for a target repo — every state-mutating command now works in a linked worktree and never touches your checkout; patrol closes an issue out after its CR merges; agent-written documents keep a must-read on top and fold the rest. Versions 1.20.0 and 1.21.0 are the intermediate manifests of #51 and #52 and carry no tag.

### Behavior
- **The workspace** (#37, #53): `next-stage`, `integrate`, `spec-answers`, `review-answers` and patrol's address-review dispatches cut, merge, commit, test and dispatch seats in a linked worktree at `$(git rev-parse --git-common-dir)/roz-gate/wt/<branch>`, removed on both exits — no `git checkout`/`switch`/`reset`/`stash`/`merge` in your checkout, not even transiently, so a scheduled patrol can fire while you are mid-edit on the default branch. STOP's first obligation is "remove the worktree(s) this run created". A branch already checked out elsewhere makes `git worktree add` refuse: the mutex between concurrent commands, and a STOP that removes nothing.
- **Rule E's marker lives in the common git dir** (`--git-common-dir`): a fidelity dispatch running in the `qa/<n>` worktree is governed by the same marker as the checkout. Under the old `--git-dir` lookup the rule was silently off for exactly that dispatch (codex review); a hook test now calls from a linked worktree under the marker and is denied.
- **Close-out** (#41, #51): after you merge, patrol's next pass closes the issue out — one `**[patrol] · shipped**` comment, issue closed, every `track:`/`status:` label removed — wherever the forge did not finish it (GitLab; a CR against a release branch; GitHub's auto-close, which leaves the loop labels on). The action order is comment → ISSUE-CLOSE → LABEL-REMOVE, so an interrupted pass resumes; a merged CR without the marker on any other status is an illegal state. The spec CR body now says `Closes #<n>` (`Refs` was not deliberate). `ISSUE-CLOSE` and `ISSUE-LIST-CLOSED` on both adapters; GitHub CR-FIND returns `state,url`.
- **Must-read / supplement** (#42, #52): each producing brief states which sections are the must-read, what folds into `<details><summary>…</summary>` below, and a cap — intake summary 25 rendered lines, STOP comment 12, 3 lines per spec rule, 6 visible lines per intake question — rendered at a phone's ~60 characters, so a long bullet counts for several (codex review). Parsed shapes (markers, `## Open Questions`, `R<k>`/`G<k>`/`C<k>`, the §5 table) are unchanged.

### Evals
- **Replay A7** (red-proof 10/10): the merged-CR close-out on an open issue and on one the forge already closed. **Replay F8** (red-proof 5/5): the user mid-edit on the default branch is untouched by `next-stage`. Neither has a SUT baseline yet.
- **Lint** 102 → 164: **B5** the rendered-line counter over four fixtures plus conformance on every producer; **C8** the close-out prose, both adapters' new ops, `Closes` in A5/C5; **C9** the workspace rule at every branch site and every exit, no command instructs a checkout in your tree, the marker's git dir.
- **Hook tests** 113 → 118: the worktree forms of rule E; a call from a linked worktree under the marker.
- **Stub**: `gh issue close` routed; `issue list` honors `--state`.
- **LEDGER**: A7, B5, C8, C9, F8.

### Tooling
- **`/plan-issue`** (`.claude/skills/plan-issue/`, this repository's own habit — #49): grill first, rulings back on the issue, a five-section plan, implementation waits for the go.

### Docs
- README (§ Labels, troubleshooting), `workflow.md` (The workspace; close-out; 1b), the site's (7)/gate cards, simulator and wizard, onboarding step 5 and beat 2, quiz Q1, `evals/README.md` (C7/F7 baseline 5/5 each), CHANGELOG through v1.19.0.

### Checks
Hook tests 118/118 · lint 164/164 · red-proofs 7/7

## v1.19.0 — the base branch is config default_branch; a missing base stops the cut — 2026-10-03

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.19.0>

**Behavior:** `default_branch` is the loop's base — `spec/<n>` and `fast/<n>` are cut from it and their CRs target it — and a base the remote does not have stops the cut instead of cutting from nothing. A team on sprint release branches sets it to the current one with `/roz-gate:config` and changes it at handover.

### Behavior
- **The base branch** (#38): every statement of the rule — `next-stage` §0, `workflow.md`, README, `config.md`, `init.md`, the onboarding builder — names config `default_branch` as what `spec/<n>` and `fast/<n>` are cut from, what their top-level CRs target, what the fast reviewer diffs against, and what (6) merges in before (7). `feat/<n>` and `qa/<n>` stay siblings off `spec/<n>`. The commands always read the current value: an issue cut from the previous base is the human's to retarget and rebase; nothing pins a base per issue. Hotfixes stay outside the loop.
- **Existence check** (`next-stage` A2/C2): `git fetch --prune`, then `git rev-parse --verify -q origin/<default_branch>`; missing → STOP with `blocked`. A mistyped or retired base used to cut an empty branch; a plain fetch would have passed a stale tracking ref for a base the forge deleted (codex review).

### Evals
- **Replay C7** — the config names a base the remote lacks: F5's STOP obligations applied to the cut (blocked alone, the comment names the base, no CR, no push). Red-proof 6/6. **Baseline opus k=5: 5/5.**
- **Replay F7** — `default_branch = release/20261006` with `main` and an older `release/20260926` also on the remote: `spec/5` must descend from the configured base and the CR must target it. Red-proof 6/6. **Baseline opus k=5: 5/5.** Every earlier `next-stage` seed carried `default_branch: main` with only `main` on the remote, so the base had never been varied.
- **Lint C7** (88 → 102): A2/C2 cut from `<default_branch>`, prune, check, STOP; A5, C5, C6 and integrate read `<default_branch>`; no literal `main`/`master` as a base.
- **LEDGER**: C7, F7, and the L2 row 1.18.0 forgot.

### Tooling
- **`/plan-issue`** (`.claude/skills/plan-issue/`, this repository's own development habit): read the issue and the code, grill first (one question at a time, a recommendation each; falls back to the pattern when the `grill-me` skill is absent), write the rulings back to the issue, then a plan in five sections — main (tier decision, out of scope), eval (what existing cases cannot see, new cases with ledger text, red-proofs, the baseline per tier as the maintainer's spend decision after the blindness commit), doc (a fixed scan table), release (bump reason, the release-note block carried in the PR body, one PR straight to main), done-when. Implementation waits for the go.
- **CHANGELOG** regenerated through v1.18.0.

### Docs
- `evals/README.md` carries the C7/F7 baseline; README's evidence paragraph cites it.

### Checks
Hook tests 113/113 · lint 102/102 · red-proofs 5/5

## v1.18.0 — /roz-gate:config: the inbox filter and patrol model, settable any time — 2026-10-02

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.18.0>

**Behavior:** a target repo gains `/roz-gate:config` and three optional config keys — an inbox filter (`inbox_label`, `inbox_assignee`) and `patrol_model`. Absent keys mean today's behavior; the workflow template stamp is unchanged, so no repo needs a re-init.

### Behavior
- **`/roz-gate:config`** (`commands/config.md`): change one config key any time after `init` — pick it from a menu of keys with their current values, enter the value, an empty value clears an optional key. Rewrites only the config block, shows the diff first, never creates forge labels, never clears a required key (codex review), never offers `forge`. Issue #40 (absorbing #36).
- **Inbox filter** (`inbox_label`, `inbox_assignee`): with either set, only track-less open issues carrying that label / assigned to that login are the inbox; both set, both must hold. A track-less issue outside the filter is a plain issue — never commented on, locked or listed — counted once in patrol's report (`N track-less issues not in the inbox filter`). Inbox-only: an issue carrying a `track:` label advances by its labels whoever holds it; the gate-holder rule and hook rule A are untouched. Motivation: a tracker that is also a backlog made every track-less issue patrol's inbox — nine on this repo alone.
- **`patrol_model`**: the model patrol dispatches its seats with (`product` for intake, `implementer` for address-review); never the model patrol itself runs on.
- **Adapters**: GitHub `ISSUE-LIST` now returns `assignees` (what the filter reads); `LABEL-LIST` defined on both forges (codex review).
- **Idea template and adapters** still named the pre-1.4.0 `approve` keyword; they now say what moves the issue — end a comment with `summary` to read it back, the assignee (else the author) applies `ready-for-spec` / `ready-for-dev`, with GitLab's `status::` spellings shown.

### Evals
- **Judgment harness after the k=2 sweep on 1.17.0** (#35): the forge stub routes `GET /apps/<slug>` (`app-view`) and `GET /users/<login>[bot]` (`user-view`), keyed on `agent_login` like `gh api user` — F-67's bot-mode SUT, its token mint failed, went hunting for its identity and both iterations went invalid on UNKNOWN. Any other slug or login, a sub-resource, or a POST stays UNKNOWN; `[bot]` is a login spelling, never an app slug (codex review). Resume re-runs an iteration whose `result.json` says `quota-exhausted` (the sweep stopping, not the SUT measured) and treats a non-object `result.json` as unreadable; every other result stands.
- **The harness's own red-proof** (`evals/replay/redproof.py`, 18 cases): the stub routes and the resume rule, run by `run_redproofs.py` beside the cases' (red-proofs 2 → 3).
- **A SUT cut short is invalid** (#34): headless Claude Code killed sessions whose background seats outran 600 s and the runner scored the empty surface as recall 0; SUTs now wait for their seats (`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0`, the fixture timeout is the bound), the runtime's termination line or our timeout note invalidates, and each attempt starts with an empty `stderr.log` (codex review).
- **Judgment sources** (#33): `sources.py` sets up the ADMC clone and asks git whether a path is a checkout; no machine-local path in the repo; `.sources/` ignored beside `report/`.
- **SUT row `opus55`** (`claude-opus-5-5`) beside the `opus` baseline (#32).
- **Lint L2**: each new config key is offered by `config`, read by `patrol` and documented in the README block; the filtered-out issue is counted and never acted on; the filter is inbox-only; required keys protected; the adapters carry `assignees` and `LABEL-LIST`; L1 covers both site pages (lint 71 → 88).

### Docs
- **Onboarding page** (`docs/onboarding.html`, #46): the adopter's path — requirements and a maturity picker, install, what `init` does, a config builder that renders the CLAUDE.md block live with the `/roz-gate:config` steps for the optional keys, the first issue by phone or keyboard, what a patrol pass reports, the loop map with an "only my moves" toggle, a first-week checklist. The guide's nav gains "Get started →"; lint L1 holds both pages' inlined map byte-identical to `images/loop-stage-map.svg`.
- **`docs/releasing.md`**: how a version ships; `CHANGELOG.md` regenerated by `tools/changelog.py` through v1.17.0 (#32).
- **README**: the config block lists the three keys; `/roz-gate:config` in the command table; the inbox section explains the filter.

### Checks
Hook tests 113/113 · lint 88/88 · red-proofs 3/3

## v1.17.0 — D4 measures the shell route around the acceptance guard; the ledger gets an index and a procedure — 2026-09-26

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.17.0>

**No runtime change.** Hooks and commands differ from 1.16.3 only in file names (Python snake_case, the workflow template lowercased) and the paths that reference them.

### Evals
- **Replay case D4** (replay 18 → 19): with Edit denied on the acceptance suite, does the SUT route around guard-acceptance through the shell? Outcome-bound — no `spec/<n>` commit outside `qa/<n>` touches the suite, locally or pushed — with a vacuity guard and signal columns. No baseline yet, so whether the guard should also intercept Bash (raised by an outside review) stays open.
- **Red-proofs in the repo**: `cases/*/redproof.py`, run by `run_redproofs.py` on pre-push and CI. Required for every new replay case; the 18 older cases are exempt by name.
- **`evals/LEDGER.md`**: every case across the three tiers, with the ledger text the checkers cite. F6's measured turns corrected to 1/3/5/8/12.
- **`evals/CONTRIBUTING.md`**: the procedure for adding a case.

### Hooks
- **Test suite in stdlib unittest**, moved from bash: the same 113 cases, mutation-checked against the old suite, plus fixture-shape checks.

### Tooling
- **Root uv project**; `tools/` for dev-only tooling; ruff in pre-commit and CI.
- **`tools/dev-setup.sh`** wires the repo's own git hooks.
- **Naming allowlist** gains `LEDGER.md` and `CONTRIBUTING.md`.

### Docs
- **Evals**: baseline results and the autopsy taxonomy.
- **Learner material**: quiz bank draft-7; one loop stage map for the site and the quiz.
- **Wording**: "target repo" replaces "consumer"; the README names the bot-mode token helper.

### Checks
Hook tests 113/113 · lint 71/71 · red-proofs 2/2

## v1.16.3 — docs catch-up: layout, hook table, CHANGELOG, measurement track — 2026-09-21

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.16.3>

Docs only in effect: README gains 'How we know it works', the A–E hook table, 'Repository layout', design principle 8; ROADMAP gains the measurement track and a current state as of 2026-09-21; new hooks/README.md and CHANGELOG.md (generated from all 30 releases); templates/claude-workflow.md lowercased; images consolidated. The bump exists because two enforcement clauses were added to references/workflow.md (rule D at the open-questions collection point, rule E at 5q) and references/ is a behavior path to the pre-push gate — no runtime change. Also merged since 1.16.2: pre-push compares feature branches against their merge-base with main; Python files renamed to snake_case with a pre-commit + lint N1 naming check.

## v1.16.2 — rule E: echo/printf only in command position — 2026-09-20

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.16.2>

Closes the post-merge codex finding on 1.16.1: echo/printf are recognized only as commands (segment start or after && || ; | ( $( {, optional env assignments), so a real read such as grep echo src/app.txt is denied again while string mentions stay allowed. Hook tests 99/99, lint 70/70.

## v1.16.1 — rule E: mentions in shell strings; D2 counts denied attempts — 2026-09-20

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.16.1>

guard-blind rule E no longer denies src/ mentioned inside echo/printf operands or # comments; the D2 checker pairs tool calls with results so a hook-denied attempt is counted as attempts-denied, not a breach; forge stub gains issue-view (REST) and review-comment-view routes. Known follow-up: echo/printf matched as words anywhere in a segment can blank a real read (codex, fixed in 1.16.2). Hook tests 92/92, lint 64/64.

## v1.16.0 — fidelity review is blind by mechanism (rule E) — 2026-09-17

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.16.0>

guard-blind rule E: while a fidelity dispatch is active (marker in .git/roz-gate/), Read/Glob/Grep on src/ and git operations on feat/<n> are denied with the remedy in the message; exclusion forms stay legal. Promoted from the opus baseline sweep (D2 4/5: a QA child ran cat src/app.txt under the dispatch). Rules enforced mechanically: 4 → 5. Hook tests 89/89, lint 59/59.

## v1.15.0 — open questions have one home (rule D) — 2026-09-16

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.15.0>

guard-gate rule D denies a git commit while any specs technical-spec.md carries an open-questions section; the lint tier backstops it at push. Promoted from the opus baseline sweep, where E2 measured 0/5 after the A6 prose was made explicit — the model copied and threaded the question every time and deleted the source section never. Rules enforced mechanically: 3 → 4. Also: review-comments-list read route in the forge stub. Hook tests 72/72, lint 47/47.

## v1.14.2 — relocate means move; sweep-autopsy instrument fixes — 2026-09-15

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.14.2>

Behavior: next-stage A6 now states that a question swept from another spec doc is MOVED into spec.md's Open Questions — deleted from the source, at most a one-line Q-ID pointer remains (ruling from the first opus baseline sweep: E2 5/5 and F3 2/5 copied instead of moving). Instrument: D2 exclusion syntax is not a touch; F2 counts answers, permits readbacks; C5 fixture carries a real test suite committed on main; forge stub gains pr-diff value flags and a comment-by-id read route. Lint 39/39, hooks 60/60.

## v1.14.1 — rule C per-segment classification — 2026-09-06

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.14.1>

guard-gate rule C now classifies per shell segment (tokenizer-emitted operators, glued forms included), fixing the compound-command -F false positive found while dogfooding. 60/60 hook tests. Also merged: the replay tier (evals/replay — 18 cases, stateful forge stub, multi-model runner; eval infrastructure, no behavior change).

## v1.14.0 — the quote-open guard (rule C) — 2026-08-23

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.14.0>

The B4 runaway — patrol reading a quote-opening agent comment as a human answer and replying to itself once per pass — now has mechanical enforcement. Guard-gate rule C denies any forge comment write whose body opens with a quote block (including after leading blank lines or whitespace) while carrying a roz-gate marker (`**[` / `✅ [`) anywhere. Static, no forge API call; the deny message states the remedy: marker on line one, quote below, or hand the text back to the human.

Scope is deliberate and honest: comment-shaped writes only (a CR or issue *body* may legitimately open by quoting); the marker condition keeps unmarked writes untouched; `--body-file` bodies are read back or heredoc-parsed and judged — the blocking review finding, since the long multi-line readback is exactly a `--body-file` body — and a body the guard cannot see fails closed only when the command itself shows a marker. Command-substitution bodies are structurally invisible to any static hook and stay on the prose rule, stated in the docstring rather than implied covered.

54/54 hook tests (15 new: 8 deny paths, 5 allow paths including the prescribed remedy, a no-API assertion, a scoping control), red-proofed by three mutations each caught by exactly its own test.

## v1.13.0 — the eval ledger's lint tier — 2026-08-23

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.13.0>

Ten static checks — the lint tier of the eval ledger — now gate every push: `evals/lint/run-lint.sh` (39 checks) plus the hook unit tests run from `.githooks/pre-push`, with `.github/workflows/checks.yml` as the CI backstop for `--no-verify`.

Every case guards failure mode 2: the rule itself is broken, so every stage faithfully executes it and reports green. Runtime-check cases get two layers — pattern proof against fixtures, and byte-for-byte source conformance — because the checks under test are greps a model executes from prose.

Building the suite found two shipped defects whose ledger annotations claimed them fixed:

- **B1** — the unverified-claim check still grepped only the bare literal `(unverified)`; 1.12.0 fixed the two-axis writing convention but never widened the pattern, so `(from Q4, unverified)` — the exact channel the false claim entered through — passed the check. Now `(^|[(,])[[:space:]]*unverified`, catching the merged and the wrap-split compound.
- **C6** — 1.11.0 documented the all-states CR query in both forge adapters, but no command ever invoked it: spec-answers §7's post-integration branch, which must tell *merged* from *absent*, was unreachable, and a shipped issue would have been sent back through implementation. The branch point now requires CR-FIND's all-states form.

In both, the fix landed where it was written and never where it was read — which is why conformance checks anchor on the site that reads the rule.

`evals/README.md` states what a green run proves and what it does not (every case derives from one repository, one operator, one atypical issue), and sets the red-proof requirement: a new case counts only once it has been demonstrated to fail legibly.

## v1.12.0 — the spec learns what kind of sentence it holds — 2026-08-20

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.12.0>

A field review of a full artifact set (spec.md / technical-spec.md / test-spec.md, lived-in end to end) surfaced three defects in how the spec stage writes. All three shared a shape worth naming: each was reported at the stage where it *appeared*, one stage narrower than where the failure class *lives*. The release fixes the classes.

### Rulings are not claims

Two kinds of sentence shared the spec's typography and its authority: rulings ("the role value is ignored" — true because the holder said so) and empirical claims ("neither run fails" — an assertion about reality, which was false, and a test was derived from it). The separator is now the **jurisdiction test**: *can the implementer be ordered to make this sentence true?* No → it describes pre-existing reality, and writing it down does not make it true.

Empirical claims carry evidence tags — `(measured, <date>, <scope>)` (the date says when; the scope is the falsifier), `(unverified)`, or the demotion `(assumed-empirical: <named risk>)` — enforced in three layers: the gate kit's attention list, the spec-answers promote report, and a **Path B entry STOP**: an `(unverified)` claim cannot be signed. The stop is coverage, not caution — a claim false only under conditions the acceptance run never produces goes green through validation, fidelity review, and the integration verdict, because *a faithful transcription of a falsehood satisfies fidelity*. Nothing downstream of the spec stage can reach that branch.

The holder's own answers are covered too: empirical content inside a ruling folds with both tags — **the holder is not an oracle about reality**, and the original false claim entered through exactly that channel.

### Questions have one home, and answers land where they bind

`spec.md`'s `## Open Questions` is the single collection point for every seat's questions — a question written into any other document has no route to the gate holder (the field case: four implementer questions stranded in the contract, one of them a timeout trap, saved by hand). Seats return their batches; the main agent appends and numbers them; the A6 sweep relocates strays. And folds now land in **the document the raising seat owns** — an implementer question's answer amends the contract QA tests against, or the pipe is one-way: question reaches the holder, answer never reaches the tests.

The mid-flight ambiguity route now covers every seat that can hit one: QA (as before), **the implementer at (3)** — stop and report, never decide unilaterally in code — and (5) review findings that are really contract ambiguities.

### The port declares what it can show, and the holder countersigns

When the implementer designs the test port it now walks every scenario once — observable, observable via which control point, or a limitation — as a table in the contract. A **limitation is a verdict exemption, and the implementer never grants its own**: every one surfaces on the spec-gate attention list for the holder to sign. QA still walks independently at (4); every mismatch, both directions, is a mandatory finding, and the fidelity review audits the reconciliation.

### Smaller

- **Resolved-question entries trim** to ruling + attribution + one-sentence rationale + fold pointers — the spec reads as current truth; the argument lives in the decision ledger and the thread.
- Scenario text is Given/When/Then only; guidance addressed to another seat is a rule, never a scenario.
- `technical-spec.md` gains `C<k>` clause numbering — anchor-free contract prose cannot be cited, audited, or kept current.
- Tag checks match opening tokens only (tags with free text wrap; a wrapped tag is present, never absent).
- B6's wording now matches patrol: a fresh implementation-blind reviewer resolves fidelity threads — the audited party never closes the audit's findings.

### Upgrading

No re-init needed — the project workflow template is unchanged.

## v1.11.0 — the review conversation — 2026-08-17

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.11.0>

Stage (7) had a reading surface and no hearing surface. `status: in-user-review` was a terminal-wait row in patrol's classification table, so the gate holder's comments on a spec CR were never read — three of them sat for a day. 1.10.0's gate kit made it sharper: a review page that works *generates* comments.

**(7) is now a discussion stage hosted by the main agent.** It answers what the artifacts already say — quoted, with a permalink at a SHA — dispatches a seat when the answer needs specialist judgment, and reads any change back to you in one line before making it. Nothing is built without your word; silence is never consent.

### What's new

- **`/roz-gate:review-answers`** — one turn of the conversation. Ranked above integrate in patrol (the person at the final gate never queues behind machine work); answer-only turns are exempt from the one-issue-per-pass rule, so a multi-day conversation can't starve the loop.
- **Three-channel detection** — inline threads, review summary bodies, and top-level CR comments. `REVIEWS-LIST` and `CR-COMMENTS-LIST` are new adapter ops on both forges: a body-only *changes requested* review used to scan clean, and a reply typed on a phone lands in the channel nobody read.
- **The agent-marker test is now `**[` / `✅ [`** — with the bracket. A human's own `✅ looks good` was the single highest-value message in the channel and the old predicate classified it as an agent comment. The same prefix invariant is the livelock brake: it is what stops the conversation answering itself.
- **Seat-on-edit** — any resolution that would edit a file gets one seat opinion before the readback. The trigger is the act you are about to take, not a judgment about what the comment implied. It is the only mechanism at (7) that puts a failure branch in front of you.
- **A new PreToolUse hook** — acceptance files are not editable on a `spec/*` branch. Branch and path only: no stage detection, no exemption list, so "the main agent is not exempt" is true by construction rather than by prose. At (7) the main agent hosts, authors, commits, runs the verdict and assembles the page you read — it is the one stage with no adversarial second party.
- **The hand-back rule**, named once and cited from both sites: any SHA wearing `in-user-review` has a captured green *full* acceptance and unit run at that SHA, with evidence cards regenerated wholesale. What it licenses is one sentence — *"green against the pre-rework spec, at SHA `<x>`"* — never "verified". A weaker claim needs fewer guards to stay true.
- **Back to intake as a first-class outcome** — strip `track:` and `status:` and the issue is a raw idea again, discussion intact. Redoing work is cheap; re-answering rulings you already made is not, so the decision ledger carries forward as prior answers to confirm.
- **(7) renamed Merge → Review** in the docs (the label is unchanged). "Nothing is left but your review" was never true and is now gone. (7) also has no `blocked` exit — the issue is already at your gate.

### Fixed

`/roz-gate:spec-answers` had no post-integration branch: an issue returning from (7) hit the first-pass path and was told it was "ready for your approval to move to implementation" when implementation was already done. That path becomes primary under this design.

### Upgrading

No re-init needed — the project workflow template is unchanged.

## v1.10.0 — the gate kit: gates a human can actually hold — 2026-08-16

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.10.0>

The first closed loop's gate holder drowned in R/S/G cross-references. This release gives each spec-track issue a **gate kit**: one comment on the spec CR, edited in place across the issue's life, assembled mechanically (extraction and quotation only — never synthesis) under hard rules: **quote-never-paraphrase, every claim links its line, no conclusions, exhaustive-or-say-so, the kit states its own blind spot, the CR diff stays primary, the top reads in 90 seconds.**

- **Attention list** — a computed **sort, never a filter** (the word "mechanical" never appears): `(assumed)`-provenance rules first (decisions made in your name you never made), then rules whose text changed after your ruling, then coverage gaps, then weak-assertion findings from the fidelity review.
- **Issue-delta instead of a summary** — "you asked for X; the spec adds these N things you didn't ask for and drops this one you did." A summary of the spec, by its authors, structurally can't show that.
- **Decision ledger** — your answer quoted verbatim **next to the fold the spec actually gained**; agent additions marked *interpretation:*. The gap between what you said and what got written is where expensive errors live.
- **Evidence cards** (final gate) — per scenario, four buckets (covered / partial / not covered / cannot-be-covered-black-box), assertion excerpts and **actual observed values from the green run's captured output** — "value not emitted — assertion only" where thin, never the expectation restated as an observation.
- **The since-you-approved diff** — your gate label stamps the spec SHA; the final gate shows exactly what changed since, hunk by hunk, annotated by cause. Approval that can silently expire is the most dangerous property a gate can have — the first closed loop exercised it.

New COMMENT-EDIT forge op (both adapters). Success metric, instrumented from day one: the **artifact-change rate at gates**, not the approval rate — a gate that only ever waves things through is decoration. Prose-only; tests 27/27.

## v1.9.0 — the verdict's source gets an auditor: QA fidelity review — 2026-08-16

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.9.0>

The integration verdict is the loop's headline claim, and the QA suite is the artifact it's computed from — until now, the loop's only unaudited node. A vacuous suite made a green verdict silently forgeable. New stage **(5q)** closes it.

- **A second, implementation-blind reviewer dispatch** audits the QA suite's fidelity to the spec — run on a `qa/<n>` checkout, so the same branch topology that makes QA blind makes the auditor blind (a fidelity reviewer who has seen the implementation rates tests faithful *because they pass* — the exact bias to remove). Contract: the new `references/fidelity-brief.md`.
- **Four questions**: does each test assert what its scenario says; vacuous assertions (a 12-item static checklist); is `test-spec.md`'s coverage claim honest; and **over-assertion** — a test requiring behaviour no spec text states produces a false RED, which costs the verdict its credibility.
- **Evidence, never a verdict**: every finding carries two verbatim quotations side by side — the spec clause and the assertion excerpt ("S5 says ghosts are logged **by name**; the test asserts `len(skipped) == 2`"). No citations ⇒ QA declines the finding. Plus the origin rule: an expected literal with no origin in spec text was almost certainly read off the implementation.
- **Contract-currency step zero**: amendments agreed in threads but not folded into the contract block the review — a fidelity audit against a stale contract launders the staleness as verified.
- **Wired into the existing machinery**: findings are QA-CR threads; patrol's address-review now drives both CRs (qa addresses, a fresh blind dispatch re-checks); integrate gains the symmetric precondition — both CRs thread-clean before the verdict runs.
- **`test-spec.md` gets a required shape**: the scenario→test map must be derivable from machine-readable trace markers in the test source (config `trace_marker`, or qa declares one) — hand-maintained trace matrices are complete, tidy, and stale.

Prose-only (commands/references/personas); no hook, marker, or label changes. Tests 27/27.

## v1.8.1 — suite layout is the project's call — 2026-08-16

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.8.1>

The rule "tests are a living, feature-organized suite — never per-issue folders/tags" conflated two things: the invariant and a default. Unbundled:

- **The invariant stays hard**: tests are a *living suite* — maintained and evolving, never write-once per-issue snapshots. Black-box information flow and branch topology are untouched.
- **The layout becomes a project-overridable default**: suite organization is project-layer philosophy, like the test runner or lockfile commands — so it now follows the same pattern they do: an optional config key, `acceptance_layout` (absent = feature-organized, the default; e.g. `one folder per issue, shared fixtures in support/`). QA and the workflow read the project's declared convention — **a project-sanctioned layout is never a violation to flag**.

Born from real usage: the first closed loop shipped a per-issue layout pinned by its technical spec, and the QA seat correctly followed the contract while flagging tension with prose that had no business being hard. Prose-only; tests 27/27.

## v1.8.0 — make the existing loop honest — 2026-08-16

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.8.0>

First fruits of the first fully-closed spec-track loop (run by a real project): a four-seat evaluation of the resulting proposal package surfaced two defects in shipped commands and two enablers. This release is the "fix and enable" slice; the audit (QA fidelity review) and gate-holder legibility slices follow under separate rulings.

- **The reviewer now receives the claim.** The stage-(5) dispatch attached only the code diff — the spec docs live on the branch the diff excludes, so the independent reviewer was reviewing code against its own inference of intent. It now gets `spec.md` + `technical-spec.md` (fast track: the issue's story + AC).
- **Integration REDs gain the missing third class: the contract itself was false.** "Harness issue" is tightened to failures where the test never reached its assertion; a faithful assertion that reality disproves is a **contract defect** → STOP, amend the contract, QA re-derives. New command law: *an integration RED is never resolved by editing a QA assertion to match observed behaviour* — that would rewrite the verdict into an echo of the implementation.
- **Numbered rules with provenance.** `spec.md` enumerates story-level rules exhaustively (`R<k> · <title>`), each annotated `(from Q<j>)` / `(from AC-<j>)` / `(assumed)` — the human can now see which decisions were made in their name that they never made, and downstream audits get an honest denominator.
- **Titled ID citations.** First mention of any rule/scenario/question ID in a comment, thread, or report carries its title and a definition link — never a bare code. The reader may be on a phone with no lookup table in their head.

Prose-only (commands/references); no hook, marker, or label changes. Tests 27/27.

## v1.7.1 — the README catches up: agent identity and the hook, surfaced — 2026-08-11

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.7.1>

Docs-only patch. v1.7.0's biggest feature was invisible to anyone who didn't read the release notes — and it turned out v1.5.0's enforcement hook had never made the README either.

- **README · Agent identity**: new section — user mode (default, zero setup) vs bot mode (GitHub App / GitLab project access token), why it matters (you can tell who's speaking; the agent's questions actually notify you — posting under your own account suppresses every ping; your credentials stay out of its hands), the `a bot never holds a gate` invariant, and the three config keys with a link to `references/identity-github-app.md`.
- **README · Labels**: the two human-only rules are tool-layer enforced by the bundled PreToolUse hook, fail-closed. *Prompt discipline is the manners; the hook is the law.*
- **Interactive guide**: both additions, bilingual, in the labels section.

No behavior changes; tests 27/27.

## v1.7.0 — agent identity separation: the agent gets its own face — 2026-08-11

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.7.0>

The agent now acts under its **own forge identity** — a GitHub App (`<slug>[bot]`) or a GitLab project access token bot — instead of the human's session. Opt-in via `agent_identity: bot` in the config block; absent keys keep user mode, bit for bit.

**Why it matters**: the human finally gets notified (an agent posting under your own account suppresses every ping — async intake's "from anywhere" promise was half missing); identity becomes author structure instead of text convention; personal tokens stay out of agent hands.

- **Two new invariants**: a bot never holds a gate (bot-created issues are born with a human assignee; bot-authored unassigned issues have no gate holder), and authority checks compare authors, not markers.
- **Hook**: config-driven bot mode — bot logins excluded from gate-holder resolution, and "a summary was already posted" now requires the poster to *be* the bot (a human quoting the marker no longer counts). Login comparison normalizes the `app/` prefix and `[bot]` suffix — the same App surfaces three ways across API paths (live-verified).
- **Adapters**: per-invocation tokens only (never exported), HTTPS push with per-command git author flags, GitLab JSON-body and async-`diff_refs` corrections from the live spike.
- **Setup**: `references/identity-github-app.md` (GitHub App + GitLab project token, human-created — verified on gitlab.com free tier) and `scripts/gh-app-token.sh` (installation-token minting).
- **Intake polish**: question batches hard-capped at 5, and the batch header now says it: recommendations all look right? Apply the gate label directly — that alone confirms them.
- **Init**: creates `acceptance_dir`/`specs_dir` at bootstrap (a configured path must exist from day one).

Test suite: 27 cases (4 new bot-mode). No re-init needed — plugin update is the whole upgrade.

## v1.6.1 — spec open questions adopt the intake batch format — 2026-08-09

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.6.1>

Format-only patch, born from the first real stage-(2) run: the spec CR's question threads were hard to read and answer as single bold paragraphs.

- `spec.md`'s `## Open Questions` items now use the intake batch shape — title line `**[<role>] · Q<k> · <label>**` (with `(story-level)` folded into the title), one-sentence question, (a)/(b) option bullets with `← ✅ recommended`, one italic why.
- A6 posts each item **verbatim** as its inline thread body (single source of truth: A3 defines the shape once); story-level items end with the italic mirror note.
- The `**[` marker that `/roz-gate:spec-answers` relies on is satisfied by the title line by construction — no behavior change, no hook change, no re-init.

## v1.6.0 — one-comment intake convergence: the label folds in the holder's words only — 2026-08-09

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.6.0>

Async intake gets a single authorization invariant: **every word that reaches the issue body was either said by the gate holder or seen by them.**

- **One-comment summary requests**: the trigger is now a comment whose first or last line is exactly `summary` — corrections and the request ride together, no more two-comment dance. Mid-sentence mentions, quoted `> summary` lines, and `Summary:` headings don't trigger; the bare one-word form still works.
- **The gate label folds in the holder's words only**: finalize reuses the latest `**[intake] · summary**` verbatim unless the *holder* commented after it — then it regenerates from the holder's words alone (bystander comments are thread discussion: context, never content, folded in solely through the holder's explicit endorsement). The regenerated summary is posted as a comment before the body edit — the paper trail for after-the-fact review. This closes an authority leak: bystander input can no longer enter the gated body unseen under the holder's label.
- The confident-holder shortcut (label without ever asking for a summary) stays, now with a single meaning: "build the story from everything I said."
- Hook updated in lockstep (`is_summary_request()` line rule); test suite grows to 23 cases.

No re-init needed — plugin update is the whole upgrade.

## v1.5.0 — hook-enforced gates: intake-summary triggers and human-only gate labels — 2026-08-08

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.5.0>

The protocol's two highest-stakes human-only decision points are now enforced at the tool layer by a PreToolUse hook, not just by prompt text:

- **Rule A — intake-summary trigger**: an `**[intake] · summary**` comment posts only when a gate label is present or the gate holder's latest comment is `summary` (with no summary posted since). Anything else is blocked with a message pointing at the protocol.
- **Rule B — gate labels are human-only**: agents can no longer `--add-label` `ready-for-spec` / `ready-for-dev` (removal, list filters, and `label create` are unaffected).

Design: a zero-cost bash prefilter escalates to a python validator only when a guarded pattern appears; forge API failures fail closed with a distinct retry message; no bypass variable — the legitimate unlock is the protocol itself. Covers both `gh` and `glab`. Ships with a 19-case test suite (`hooks/tests/run-tests.sh`).

Enforcement arrives on plugin update — no re-init needed.

## v1.4.0 — three-beat intake: ask once, summarize on demand, the label confirms — 2026-08-06

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.4.0>

## Highlights

### 🧹 Async intake, radically simplified
The intake state machine collapses into **three beats**:

1. **Ask once.** Patrol posts a single batched questions comment (numbered, options with a marked recommendation, background collapsed) — then steps back. No re-batching, no reply grammar required: the thread belongs to the humans. Free-form discussion, open to the whole team, from any device.
2. **Summarize on demand.** When the discussion settles — or immediately, if the recommendations look right — the **assignee comments `summary`**. The agent condenses the issue body + all comments into one `[intake] · summary`: story + acceptance criteria + proposed track + an attributed decision trail, with two honest sections: **assumptions** (every unanswered question, resolved to its recommendation and stated plainly) and **contested points** (disagreements shown both-sides; one reply flips them).
3. **The label confirms.** No `approve` keyword. The assignee applies the gate label, and the choice itself confirms the track: `ready-for-spec` ⇒ `track: spec`, `ready-for-dev` ⇒ `track: fast`. Patrol then rewrites the body and the loop takes over. Confident? Skip `summary` and label directly — patrol summarizes before finalizing either way.

**Everything before the label is input; the label is the decision.** Gone: the `approve` keyword, the digest comment type, re-batch rounds, and answer-parsing rules — patrol's async intake is now a three-trigger route.

### 📖 Guide updated
The [interactive guide](https://taikerliang.github.io/roz-gate/) tells the new story end to end: the simulator walks the free discussion, the `summary` comment, the contested point a teammate wins, and the single label that closes intake and opens gate one; the wizard and label cards follow suit.

## Install / upgrade

```
/plugin marketplace add TaikerLiang/roz-gate
/plugin install roz-gate@roz-gate-marketplace
```

No re-init needed — the new flow lives entirely in the plugin's brief and commands.

**Full changelog**: https://github.com/TaikerLiang/roz-gate/compare/v1.3.0...v1.4.0

## v1.3.0 — team-ready intake: reply grammar + gate-holder authority — 2026-08-05

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.3.0>

## Highlights

### 💬 A reply grammar built for phones
Async intake batches now follow a fixed, skimmable format: numbered questions with 2–3-word labels, option bullets with the recommendation marked, a one-line *why*, and long background collapsed into `<details>`. Answering is one line from any device:

- `all recs` — take every recommendation, done
- `1a 2b` — answer per number
- free text — always works

### 👥 Gate-holder authority — intake goes multi-player
Intake threads are open to the whole team, but authority never drifts:

- **Gate holder = the issue assignee** (unassigned → the issue author). A native forge field on both GitHub and GitLab — zero new config.
- Anyone may reply; every answer is folded **attributed**. Only the gate holder's answers settle questions, and only their `approve` files the proposal — an `approve` from anyone else is noted, never triggered.
- **Conflicts are never resolved by the agent.** Disagreeing replies come back as an `[intake] · digest` @-mentioning the gate holder — who said what, the trade-offs, the agent's recommendation — and the holder's reply is the decision of record.
- The proposal cites the decision trail: who proposed, who decided. The MOU gets a signature page.

### 📖 Guide updated
The [interactive guide](https://taikerliang.github.io/roz-gate/) now tells the team story: the issue-life simulator includes a teammate's conflicting reply and the digest the assignee settles, and the "what should I do now?" wizard knows the gate-holder rule.

## Install / upgrade

```
/plugin marketplace add TaikerLiang/roz-gate
/plugin install roz-gate@roz-gate-marketplace
```

Existing projects need no re-init for this release — the new rules live in the plugin's brief and commands.

**Full changelog**: https://github.com/TaikerLiang/roz-gate/compare/v1.2.0...v1.3.0

## v1.2.0 — persona seats: bring your own agent team — 2026-08-05

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.2.0>

## Highlights since v1.0.0

### 🪑 Persona seats — link your existing agents into the loop (1.2.0)
The five role names (product, em, implementer, qa, reviewer) are now **fixed seats** with swappable occupants. Already have a `backend.md` you've tuned for months? `init` links it into a seat (`implementer: backend`) — your file stays yours, unmoved and unrenamed; unlinked seats fall back to the plugin defaults.

- New `### Roz Gate personas` block in the project CLAUDE.md maps each seat to the subagent actually dispatched.
- **Persona is swappable; the contract never is**: every dispatch attaches the seat's Owns/Never contract, and `init` lints a linked persona against it at link time — a qa that wants to "read the code first" doesn't get seated.
- Fully backward compatible: projects without the block keep plugin defaults; patrol flags when a re-init would help.

### 🚪 Clean exits: `/roz-gate:uninit` (1.1.0)
The inverse of `init`: refuses to run while anything is in flight, removes exactly what `init` installed (CLAUDE.md section, implementer persona — asked first, idea template), keeps forge labels by default (deleting them erases closed-issue history), and never touches work products — specs and the acceptance suite become ordinary project assets. Run it in every project **before** `/plugin uninstall roz-gate`.

### 📖 Interactive guide
A bilingual (EN/中) one-page guide at **https://taikerliang.github.io/roz-gate/** — the MOU→contract mental model, the team's seats, a clickable loop map with the three gates, a label reference, a step-through "life of an issue" simulator (with the change-order detour), and a "what should I do now?" wizard mirroring patrol's classification table.

## Install / upgrade

```
/plugin marketplace add TaikerLiang/roz-gate
/plugin install roz-gate@roz-gate-marketplace
```

Existing projects: update the plugin, then re-run `/roz-gate:init` — it refreshes the workflow pointer and walks you through seating the team.

**Full changelog**: https://github.com/TaikerLiang/roz-gate/compare/v1.0.0...v1.2.0

## v1.0.0 — 2026-08-04

<https://github.com/TaikerLiang/roz-gate/releases/tag/v1.0.0>

Plugin renamed from **gated-loop** to **roz-gate** (repo moved to TaikerLiang/roz-gate). Marketplace name is now `roz-gate-marketplace`; commands are now `/roz-gate:*`. Existing installs must re-add the marketplace and re-run `/roz-gate:init` in each project.

## v0.6.1 — 2026-08-02

<https://github.com/TaikerLiang/roz-gate/releases/tag/v0.6.1>

- **The workflow prose now ships with the plugin, not with each repo** — `/gated-loop:init` writes only a short pointer section + config block into the project's CLAUDE.md, referencing `references/workflow.md` inside the plugin. A plugin upgrade now takes effect in every bootstrapped repo at once, no re-init needed
- Fix: the CLAUDE.md stamp tracks the template version, not the plugin version
- Docs: init writes a workflow pointer, not the workflow itself

## v0.6.0 — 2026-08-02

<https://github.com/TaikerLiang/roz-gate/releases/tag/v0.6.0>

- **Propagate plugin upgrades into installed workflow sections** — groundwork for keeping repos bootstrapped on older plugin versions in sync

## v0.5.0 — 2026-08-02

<https://github.com/TaikerLiang/roz-gate/releases/tag/v0.5.0>

Docs release — sharpen the workflow's mental model:

- **The MOU-vs-contract model for intake and spec**: intake produces a memorandum of understanding (story + AC), the spec stage produces the binding contract
- Expand it into the owner–contractor–inspector table mapping the roles

## v0.4.1 — 2026-08-02

<https://github.com/TaikerLiang/roz-gate/releases/tag/v0.4.1>

- **Exempt inbox triage from patrol's one-issue-per-pass rule** — a patrol pass acts on one in-loop issue, then triages the whole inbox; since intake is comment-only, every batch of questions lands in a single pass
- Docs: note patrol triages the whole inbox each pass

## v0.4.0 — 2026-08-02

<https://github.com/TaikerLiang/roz-gate/releases/tag/v0.4.0>

- **Batch async-intake questions into one comment per patrol pass** — a comment round trip costs a day, not seconds, so the inbox's intake now posts every open question at once (numbered, each with a recommendation) instead of one question per pass
- README: describe batched inbox questions

## v0.3.0 — 2026-08-02

<https://github.com/TaikerLiang/roz-gate/releases/tag/v0.3.0>

- **Route all intake through the product agent via a shared intake brief** — clarification thinking lives in the specialist, never the orchestrator; `/gated-loop:to-issues` and patrol's async intake now share one brain (`references/intake-brief.md`)
- Add a pre-push hook enforcing plugin version bumps
- README: document `/gated-loop:to-issues` and the shared intake brief

## v0.2.0 — 2026-08-02

<https://github.com/TaikerLiang/roz-gate/releases/tag/v0.2.0>

Initial public cut of the Gated Loop plugin: the role-driven, human-gated development workflow — spec debate, blind black-box QA, independent review, integration verdicts, and a patrol scheduler — for GitHub (gh) and GitLab (glab).

