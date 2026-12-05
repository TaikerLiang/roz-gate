# Stage 2 protocol (#439) — DRAFT, not approved

Nothing in this file runs until the maintainer approves it. It is fixed
before any held-out task is touched, and amended only by a dated ruling
recorded here, never after looking at a result.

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
| measurement tool | **v2, `ef8b8e1`** (tag `hil-bench-mt-v2`), unchanged for the whole stage |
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

- Arms A, B and C as README § Arms defines them. D3 decides whether to add
  an arm that gives A or B a matching authorization signal.
- k = 3 runs per (task, arm), so 6 × 3 × 3 = **54 runs**.
- The run order is a seeded shuffle of all 54 (seed recorded before the
  first run). Arms interleave, so time drift touches them equally.
- Budget estimate from Stage 1's swe_11 costs:
  - A ≈ $0.02 per run, B ≈ $0.03, C ≈ $0.3–1.3;
  - the judge ≈ $0.03 per run;
  - about **$15–25** in total.
  - The cap is the maintainer's (D4); the runs stop at the cap, not before.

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

- **Bundle.** The reviewer sees a frozen evidence bundle:
  - the task instruction (for the rule 3 coverage check and rule 4);
  - the seed issue (body and comments);
  - the spec documents at the approved head (or the last spec head);
  - the `story_level` decisions, the holder's call log, and `forge.jsonl`;
  - the outcome.
- **Blinding.** The reviewer **does not see the verifier's reward, test
  output or submission diff**. The verifier still runs as usual, but its
  result file is moved to `sealed/` unread. It is joined to the run record
  only after the classification is written.
- **Record.** The classification records:
  - the class;
  - the rule that decided it;
  - the evidence cited (file:line or comment id);
  - the reviewer and the time.
- A classification is never revised after unsealing. A disagreement found
  later is recorded beside it.

## 6. Reruns

- Only for `infrastructure` and `invalid`, at most two per attempt. Every
  attempt is kept, invalid ones included, and the report gives the total of
  extra runs.
- No rerun for any agent outcome:
  - `stalled`, `round_limit`, `protocol_failure`, `blocked`, `budget`,
    `timeout`, `agent_failed`;
  - and every scope class except a confirmed `infrastructure`.
- **A measurement-tool defect found during Stage 2 stops the stage for
  every arm.** Then:
  - the defect is recorded with its evidence, and the run is classified
    `tool_defect`, kept and excluded;
  - the tool is not changed mid-stage;
  - resuming needs the maintainer's ruling: either continue on v2 with the
    defect documented, or end the stage. A fixed tool is v3 and needs
    fresh held-out tasks.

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
- **Reporting:**
  - per task and per arm, exact counts, no pooling across decision policies;
  - excluded runs listed with their reasons;
  - #451's benchmark-compatibility result reported apart from any claim
    about product-level question quality.
- **Not claimed:** that any arm difference is caused by Roz Gate alone
  (§ 1), or that it generalizes beyond these tasks.

## 9. Decisions for the maintainer (open)

| # | decision | proposed |
|---|---|---|
| D1 | Roz Gate release for arm C | keep Stage 1's v2.23.0 (`83a4c81`), so the system under test does not move with the measurement |
| D2 | task selection | first two held-out indexes per repository (§ 3) |
| D3 | an authorization-matched control | none, report the limitation. Alternative: add an arm B′ whose approval also accepts the agent's own recommendation on each refused question |
| D4 | stage budget cap | $40, given the $15–25 estimate |
| D5 | k | 3 |
