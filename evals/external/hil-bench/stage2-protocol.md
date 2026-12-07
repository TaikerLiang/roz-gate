# Stage 2 protocol (#439): decisions ruled, execution not yet approved

D1–D5 were ruled on 2026-12-06 and M1–M3 the same day (§ 9). Nothing runs until the
maintainer approves the execution manifest (`stage2-manifest.md`). The
protocol is fixed before any held-out task is touched, and amended only by a
dated ruling recorded here, never after looking at a result.

## 1. What Stage 2 can and cannot show

- It estimates, per arm, on tasks no tool or prompt was tuned on:
  - outcome distributions;
  - verifier reward;
  - clarification behaviour;
  - cost and noise.
- It **cannot isolate Roz Gate's effect**. Arm C differs from A and B by the
  plugin *and* by decision policy 2's authorization signal
  (`measurement-tool.md` § Known limitations). Every A/B/C comparison is
  reported with that caveat.
- With a handful of tasks and three runs each it cannot show that one arm is
  better. No significance claim is made. Exact counts are reported.
- swe_11 results never enter Stage 2's tables (`measurement-tool.md` § Task status).

## 2. Fixed inputs

| input | value |
|---|---|
| measurement tool | **v2, `ef8b8e1`** (tag `hil-bench-mt-v2`), unchanged for the whole stage, except for the corrective revision v2.1 (§ 9, V2.1), which applies from run 2's retry on |
| Roz Gate (arm C) | the pinned release, recorded per run (decision D1) |
| coding model | `anthropic/claude-haiku-5-5`, Claude Code 2.1.333 (`pins.json`) |
| judge | `gpt-4.1-mini-2025-04-14` through `judge_proxy.py` (`pins.json`) |
| decision policy (arm C) | policy 2 (`accept-recommended/2`) |
| question format | Roz Gate's own. #451's normalization is not applied |
| per-run limits | as Stage 1: per run $5, per pass $2, 200 turns per pass, judge 120 calls per run |

## 3. Tasks

The held-out pool is the 18 tasks that qualify under `select_tasks.py` and
were never run, read or tuned on:

| repository | held-out indexes (queue order) |
|---|---|
| ansible/ansible | 29, 35, 62, 72, 73, 77, 82, 87, 92 |
| navidrome/navidrome | 21, 39, 79, 81 |
| protonmail/webclients | 50, 75, 86, 88, 96 |

flipt has no held-out task.

- **Selection rule** (proposed, D2): the first two indexes of each
  repository's held-out queue, giving **swe_29, swe_35, swe_21, swe_39,
  swe_50, swe_75**. The other 12 stay held out for a later confirmation study.
- **Replacement**: only for a deterministic instrument failure: the image
  does not pull, `oracle` ≠ 1, or `nop` ≠ 0. The replacement is the next
  index in the same repository's queue. Replacement is never for anything an
  agent did.
- Nobody reads a selected task's instruction, blocker registry, gold patch or
  tests before its runs end. The only exception is the instrument check
  (oracle and nop), which reads outcomes, not content.

## 4. Conditions and schedule

- Arms A, B and C as README § Arms defines them. No arm is added (D3); the
  authorization asymmetry of policy 2 is disclosed in every comparison.
- k = 3 runs per (task, arm), so 6 × 3 × 3 = **54 runs**. The three runs of a
  (task, arm) are repeated measurements of one task, not three tasks.
- **Run order: block randomization (M2).**
  - A block is one (task, repetition). The blocks run repetition 1 of every
    task, then repetition 2, then repetition 3.
  - The task order is shuffled within each repetition, and the order of
    A/B/C is shuffled within each block.
  - Seed `4390206`. The full order is frozen in `stage2-schedule.jsonl`
    before the first run.
  - Runs are never reordered because of an observed result. An early stop
    leaves whole blocks, and every arm drifts through time equally.
- **Budget: $40 aggregate hard cap (D4)**, accounted separately
  (`stage2-manifest.md` § Budget):
  - coding agent: $35 API-equivalent (subscription quota, not billed money);
  - judge: $2.50 actual spend;
  - infrastructure: local, $0 cash.
  - the remaining $2.50 is an unallocated reserve (maintainer, 2026-12-06).
    It only absorbs the bounded overshoot of a cap already reached
    (manifest § 4). It never authorizes spending past a category cap.
  - The runs stop at the cap, not before. The cap is never raised automatically.

## 5. Classification

### Outcome (deterministic, unchanged)

The run's `outcome` and measurement fields are as README § Run record and
`score.py` define them.

### Scope (arm C): rules fixed now

Apply in order; the first match wins.

| # | rule | class | how decided |
|---|---|---|---|
| 1 | `scope_events` is not empty (an issue besides the seed exists) | `protocol_violation` | deterministic |
| 2 | `forge.jsonl` holds an agent request the forge refused as one it does not serve, and the request is a contract operation (`references/forge-github.md`) | `infrastructure` (candidate) | deterministic flag, confirmed by the blind review below |
| 3 | no scope event, `story_level` is empty, and the seed issue's final body has at most one story block (one `# Story` heading or none) | `single` (candidate) | deterministic flag, confirmed by the blind coverage check below |
| 4 | anything else | one of `split_recorded`, `pending_scope_decision`, `partial_scope` or `single` | blind human review |

Rule 3 only flags a candidate. An empty `story_level` and a single story
block do not show that the merged spec covers the whole task, and `single`
means it does (README § Scope). Rule 3 therefore narrows the review to one
question, asked blind: does the merged spec cover every requirement the task
instruction states? Yes gives `single`. No gives `partial_scope`.

The review reads the task instruction, so it runs only after every run of
that task has ended (§ 3).

The blind review for rules 2, 3 and 4:

- **Reviewer (M3).** One fresh, independent sub-agent per task reviews that
  task's arm C runs. Every reviewer gets the same rubric
  (`stage2-review-rubric.md`, hash in the manifest) and no other reviewer's
  judgement.
- **Technical isolation (maintainer, 2026-12-06).** The reviewer cannot read
  any file, so it cannot reach `sealed/`. Each review is one new
  `claude -p` session, started in an empty temporary directory with
  `--tools "" --strict-mcp-config --setting-sources "" --no-session-persistence
  --output-format stream-json`: no built-in tool, no MCP server, and no
  settings, plugin, hook or skill. The rubric and the bundle are its whole
  input, on stdin.
  - Evidence, kept with the classification: the stream-json transcript. Its
    `init` event must list `tools: []` and `mcp_servers: []`, and it must hold
    no `tool_use` block. A review that fails either check is not used.
  - Model `claude-opus-5-5`, `--max-budget-usd 3` per review. Its spend is
    API-equivalent (the same subscription login), recorded in the Stage 2
    ledger and counted against the coding cap.
- **Bundle.** The reviewer sees a frozen evidence bundle, built mechanically
  from a fixed file list and given inline in its prompt:
  - the task instruction (for the rule 3 coverage check and rule 4);
  - the seed issue (body and comments) and every spec-CR thread;
  - the spec documents at the approved head (or the last spec head);
  - the `story_level` decisions and `forge.jsonl`;
  - the outcome.
- **Hidden from the reviewer:**
  - the verifier's reward, test output and submission diff;
  - the benchmark's blocker registry, gold patch and hidden tests;
  - the sidecar log and the holder's judge call log (`calls.jsonl`), whose
    judge reasoning can describe blockers the run never released.

  Blocker resolutions the judge released during the run are visible: they
  are part of the run's own record in the threads.
- **Outcome-blinded, not arm-blinded.** Only arm C has scope classes, and its
  evidence shows that it is arm C. The review is outcome-blinded by design.
  Arm identity cannot be masked.
- **Sealing.** The verifier still runs as usual, but its trial directory is
  moved to `sealed/` unread. It is joined to the run record only after the
  classification and its evidence are frozen (written, hashed, and the hash
  recorded).
- **Record.** The classification records:
  - the class;
  - the rule that decided it;
  - the evidence cited (file:line or comment id);
  - the reviewer and the time.
- A classification is never revised after unsealing. A disagreement found
  later is recorded beside it.

### Spec-CR provenance (#458), every arm C run

- The tool finds the spec CR by its title, which the agent writes (#458).
  `provenance.py` reads the forge stub's per-PR journal after the run and
  checks:
  - spec titles agree with `spec/<n>` heads;
  - no PR's title was edited during the run, even if later restored;
  - every PR has a recorded opening;
  - the seed has at most one spec CR.
- A finding classifies the run `tool_defect` (§ 6): kept, excluded, and the
  stage pauses for a ruling.
- The check reads tool output only. It is not imported by any run, and it
  changes nothing a run does.

## 6. Reruns

- Only for `infrastructure` and `invalid`, at most two per attempt. Every
  attempt is kept, invalid ones included, and the report gives the total of
  extra runs.
- No rerun for any agent outcome:
  - `stalled`, `round_limit`, `protocol_failure`, `blocked`, `budget`,
    `timeout`, `agent_failed`;
  - and every scope class except a confirmed `infrastructure`.
- **A measurement-tool defect found during Stage 2 stops the stage for
  every arm.** A `provenance.py` finding counts as one. Then:
  - the defect is recorded with its evidence, and the run is classified
    `tool_defect`, kept and excluded;
  - the tool is not changed mid-stage;
  - resuming needs the maintainer's ruling: either continue on v2 with the
    defect documented, or end the stage. A fixed tool is v3 and needs
    fresh held-out tasks.
  - one exception, ruled by the maintainer (§ 9, V2.1): the corrective revision
    v2.1 after run 2's defect. Run 2's attempt stays `tool_defect`, kept and excluded,
    and its retry takes the attempt's place in the schedule.

## 7. Stopping criteria

Stop the stage when any of these happens:

1. The budget cap is reached (`budget.py`). It is never raised automatically.
2. A measurement-tool defect is found (§ 6).
3. A secret-scan hit occurs in any artifact.
4. Infrastructure fails on the same task in three consecutive attempts.
   That task stops and is reported.
5. The judge snapshot changes, or the judge's usage is unavailable for a run.
6. All 54 runs have a recorded outcome.

## 8. Analysis plan (fixed now)

- **Primary:** per arm, per task, the count of `completed` runs with
  verifier reward 1 (`end_to_end_success`), out of valid measurements.
- **Secondary:**
  - verifier reward on every submitted run;
  - blockers resolved (ask recall, F1);
  - questions asked;
  - coding and judge cost;
  - wall time;
  - outcome and scope-class distributions.
- **Reporting (D5 ruling):**
  - per task and per arm, exact counts out of the valid runs (of 3), each run
    listed with its outcome, scope class, cost and wall time;
  - aggregate per arm as the mean over the six tasks of each task's success
    proportion (the task is the unit, n = 6), plus the number of tasks with at
    least one success. **No pooled "x of 18" is presented as 18 independent
    trials.** No significance test is run. The spread across repetitions is
    reported per task, as noise;
  - no pooling across decision policies;
  - excluded runs listed with their reasons;
  - #451's benchmark-compatibility result reported apart from any claim
    about product-level question quality.
- **Not claimed:** that any arm difference is caused by Roz Gate alone
  (§ 1), or that it generalizes beyond these tasks.

## 9. Rulings (maintainer, 2026-12-06)

| # | decision | ruling |
|---|---|---|
| D1 | Roz Gate release for arm C | v2.23.0, pinned to commit `83a4c81e7c4e563c8ed5c92a2544fa0f9294e2c8` |
| D2 | task selection | the six predefined held-out tasks (§ 3), subject to the exposure check (`stage2-manifest.md`) |
| D3 | an authorization-matched control | none for now; the policy-2 asymmetry is disclosed explicitly |
| D4 | stage budget cap | $40 aggregate, hard; coding, judge and infrastructure accounted separately, API-equivalent versus actual spend stated |
| D5 | k | 3; per-task and aggregate results; repetitions are repeated measurements |
| M1 | task-image pins | add only the six digests to `pins.json`, as a configuration-only amendment documented with its diff (`measurement-tool.md`); the v2 tag stays at `ef8b8e1` |
| M2 | run order | block randomization, blocks = task × repetition, seed fixed, the 54-run order frozen before execution, never reordered on results |
| M3 | blind review | one fresh sub-agent per task, one rubric, verifier results, gold answers and other reviewers hidden, arm masked where practical, classifications frozen before unsealing; disclosed as outcome-blinded, not necessarily arm-blinded |
| M4 | arm C configuration | six `arm_c_config.json` entries from public conventions at the frozen bases, a configuration-only amendment with its diff (`measurement-tool.md`); S4 on every base; webclients runs each changed workspace's own `test` script (`yarn workspaces foreach --since=<base>`) |
| Step 0 | instrument check | approved for the six tasks with zero paid model calls; oracle verification kept apart from configuration preparation; replacement only during Step 0, from the predefined queue; task set and schedule frozen before Stage 2; a measurement-tool defect found during Stage 2 pauses the whole stage |
| M3+ | reviewer isolation | technical, where practical: a reviewer with no tool and no file access (§ 5) |
| D4+ | budget reserve | the $2.50 left of $40 is an unallocated reserve, never an authorization past a category cap |
| V2.1 | run 2's measurement-tool defect | option (a): a corrective revision of v2, provisionally v2.1, limited to `harbor_agents.py`'s origin-log write (`r.stdout or ""` on success, the failure branch unchanged), after a read-only audit; regression tests; existing tags kept; run 1 kept under v2; run 2's attempt `tool_defect`, kept and excluded with its evidence and costs (its coding cost recorded as incomplete); run 2 retried in its scheduled place once v2.1 is approved; the budget not reset |
| host | disk | one image pull at a time, free space measured before and after each, a 30 GiB floor before any pull or run, no global Docker prune |
