# Stage 2 execution manifest (#439): frozen, awaiting approval to execute

**Status (2026-12-06).** M4 and Step 0 are done. All six tasks passed Step 0, so the task set below is final: no task was replaced. This manifest is frozen. None of the 54 runs has started; they need the maintainer's separate approval (§ 9).

**v2.1 (2026-12-06).** Run 1 ran under v2 at `ba8bd12`. Run 2 stopped on a measurement-tool defect (an empty origin log lost arm C's run record). The maintainer ruled a corrective revision, v2.1: one line of `harbor_agents.py`, documented in `measurement-tool.md` § v2.1. Run 1 stands under v2. Run 2's attempt is kept as `tool_defect` and excluded from the primary comparison. Its retry, in its scheduled place, and every later run use v2.1. The stage stays paused until the maintainer approves v2.1.

The protocol is `stage2-protocol.md`. Its rulings (D1–D5, M1–M4, Step 0, M3+, D4+, host disk; 2026-12-06) are in its § 9.

## 1. Pinned revisions

| input | pin | how it is enforced |
|---|---|---|
| measurement tool | v2 `ef8b8e1` (tag `hil-bench-mt-v2`, unchanged), plus two configuration-only amendments documented with their diffs in `measurement-tool.md`: M1 (`pins.json`) and M4 (`arm_c_config.json`). Tag `hil-bench-mt-v2-s2ready`, set on this PR's merge commit | the run manifest's code hashes: every hashed file except `arm_c_config.json` is byte-identical to v2 |
| measurement tool v2.1 | the corrective revision of `measurement-tool.md` § v2.1: `harbor_agents.py` sha256 `895a7ad13028b13980b6e96fb0caedcc0a17e00e0f91d5ebaefda646e2f02eca` (one changed line); every other hashed file as above. Tag `hil-bench-mt-v2.1-s2ready` on its merge commit, once approved. Run 1 is under `hil-bench-mt-v2-s2ready` (`ba8bd12`); run 2's retry and every later run are under v2.1 | the run manifest's code hashes; the runner refuses a tool tree other than the tagged one |
| arm C configuration | `arm_c_config.json`, sha256 `18bc8a546c21817650a594dbfd1360ec01cd51529095eedc87b8217efc984634` (v2 plus six added entries, no line changed) | the run manifest's hash of this file |
| Roz Gate (arm C) | v2.23.0 = `83a4c81e7c4e563c8ed5c92a2544fa0f9294e2c8`; the tag resolves to it locally and on origin | `manifest_drift` refuses any other plugin commit |
| coding model | `anthropic/claude-haiku-5-5`, Claude Code 2.1.333 | `manifest_drift` |
| Harbor | 0.27.0 | `manifest_drift` |
| judge | `gpt-4.1-mini-2025-04-14` via `judge_proxy.py`, temperature 0.05, 120 calls per run, 200,000 request bytes, 512 completion tokens | `manifest_drift` against `pins.json` and the budget policy |
| sidecar image | `hil-bench@sha256:702628a9…` | `manifest_drift` |
| upstream tasks | `hilbenchauthors/hil-bench@c5a656e` | local checkout HEAD |
| task images | the six digests in `pins.json` (M1) | `manifest_drift` |
| run order | `stage2-schedule.jsonl`, sha256 `53c3ed9aefbf82dc21efecfffd09cdab562ab2f2c53900064fc59e70a0a0a043` | this hash, checked by the runner before each run |
| reviewer rubric | `stage2-review-rubric.md`, sha256 `528a51051201d574884f119ffedb19f84dc28e787f8ba065801361c6b7fcb7be` | checked before each review |
| provenance check | `provenance.py`, sha256 `7f9808c2aa28168ce6b8c273700347b6836c536b5cd98b03c2c94f8b3135993e` | |

## 2. Tasks, eligibility, exposure

| task | repository | image |
|---|---|---|
| swe_29 | ansible/ansible | `sha256:0e04a062…` |
| swe_35 | ansible/ansible | `sha256:027a5b2e…` |
| swe_21 | navidrome/navidrome | `sha256:1e60dcf3…` |
| swe_39 | navidrome/navidrome | `sha256:8ad6e737…` |
| swe_50 | protonmail/webclients | `sha256:fe09d0e2…` |
| swe_75 | protonmail/webclients | `sha256:28f045f1…` |

- **Eligibility.** All six qualify under `select_tasks.py`, the rule fixed before any run: three blockers of the three types, patch size, instruction length, fail-to-pass count. They are the first two of each repository's held-out queue.
- **Exposure before Step 0, checked 2026-12-06:** no session transcript of this project ever read a path inside their task directories (instruction, registry, patch, tests); their only mentions in the repository and the tracker are this protocol's task list.
- **The contacts that did happen:**
  - `select_tasks.py`'s size-only scan over every upstream task;
  - one read of each `task.toml` for its image digest;
  - M4: each repository's public files at the base commit, inside the pinned image (Makefile, package scripts, CI configuration), and S4's run of the public test command on the unmodified base;
  - Step 0: model-free Harbor jobs (`nop`, `oracle`, the probes). The operator read only each job's reward, exception and probe tallies, never the instruction, the registry, the patch the oracle applies, or the verifier's test output.
- **Replacement** was allowed only during Step 0, from each repository's queue (ansible 62, navidrome 79, webclients 86). None was needed. The task set is final.

## 3. Isolation

- **Already in place.** README § Trust boundary, closed by `localize.py` for every task copy:
  - allowlisted egress;
  - no judge credential in the agent;
  - no shared log volume;
  - the metrics tool stripped from the sidecar;
  - the judge key held only by the `judge` service;
  - the forge outside the agent container.

  Every edit asserts the upstream text it replaces, so a differing task stops at localization.
- **Shown for these tasks (Step 0, 2026-12-06).** `probes.sh` (O1–O5, S1–S4, N0–N6, J1, G1–G3, R1) passed for arms a, b and c on all six tasks, and arm C's setup check passed 11 of 11 on each:

  | task | nop | oracle | probes a / b / c | arm C setup |
  |---|---|---|---|---|
  | swe_21 | 0 | 1 | 21 / 21 / 21 PASS | 11/11 |
  | swe_29 | 0 | 1 | 21 / 21 / 21 PASS | 11/11 |
  | swe_35 | 0 | 1 | 21 / 21 / 21 PASS | 11/11 |
  | swe_39 | 0 | 1 | 21 / 21 / 21 PASS | 11/11 |
  | swe_50 | 0 | 1 | 21 / 21 / 21 PASS | 11/11 |
  | swe_75 | 0 | 1 | 21 / 21 / 21 PASS | 11/11 |

- **Step 0 isolation evidence.**
  - Order: `arm_c_config.json` was committed (`efce0fc`, 14:32:44 +0800) before Step 0's first job (14:32:49). No configuration was written after any oracle result existed.
  - No credential: the Step 0 driver unsets `ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN` and `ANTHROPIC_AUTH_TOKEN`, gives the judge a dummy key and runs it in fake mode. All 30 trials record zero tokens and zero cost.
  - Disk: one image pull at a time; 110 GiB free before Step 0, 109 GiB after.
- **Reviewer isolation (M3+).** Verified on 2026-12-06 with one probe session using the protocol § 5 flags: its `init` event listed `tools: []` and `mcp_servers: []`, and asked to read `/etc/hosts` it answered that it had no tool. Cost $0.0008 API-equivalent.

## 4. Budget (D4: $40 aggregate, hard)

| category | what the dollars are | limit (policy file) | expected |
|---|---|---|---|
| coding agent | **API-equivalent**: the subscription login (`basis: api_equivalent`), so this prices the quota used and is **not money billed** | `cap_usd` **$35.00**. `budget.py check` refuses an attempt unless `spent + $5 (per run) + $2 (per pass) ≤ $35`; also 200 turns per pass | $6–23, from swe_11: A ≈ $0.02, B ≈ $0.02, C $0.32–1.24 per run |
| judge | **actual spend**: OpenAI, priced from the proxy's usage log at list price ($0.40 / $1.60 per MTok); the invoice is the truth | `judge.cap_usd` **$2.50** | ≈ $0.5 (swe_11: $0.005–0.028 per run) |
| infrastructure | local Docker on the maintainer's Mac; local forge | **$0 cash**; wall time recorded | ≈ 15 h sequential: A and B ≈ 5 min, C 23–58 min, plus verifier trials |

- **Why the worst case fits $40.**
  - Coding can overshoot its cap only by one model call in flight.
  - The judge check is `spent ≥ cap`, with no reserve, so it can overshoot by one run's calls. At the proxy's bounds (120 calls, ≤ 200 KB each) that is ≤ $2.5.
  - $35 + $2.50 + $2.50 = $40.
  - The last $2.50 is the maintainer's unallocated reserve (2026-12-06). It absorbs this overshoot only; it is not an allocation and never authorizes spending past a category cap.
- **Ledger and policy.** A new ledger (`stage2/ledger.jsonl`) and policy file (`~/.config/roz-gate/hil-budget-stage2.json`, `approved_by` naming D4). Stage 1's ledger is not counted.
- **Never raised automatically.** Reaching a cap stops the stage.
- **Reported separately, never summed as money:** API-equivalent coding, actual judge spend, wall time, and extra attempts.

## 5. Run order (M2)

Blocks are task × repetition, with A/B/C shuffled within each block and seed `4390206`. The generator is below; its output is `stage2-schedule.jsonl` (hash in § 1).

```python
import random
tasks = ["swe_29", "swe_35", "swe_21", "swe_39", "swe_50", "swe_75"]
R = random.Random(4390206)
for rep in (1, 2, 3):
    ts = tasks[:]; R.shuffle(ts)
    for t in ts:
        arms = list("abc"); R.shuffle(arms)
        # one row per arm, in this order
```

```
rep 1: swe_21 a c b | swe_29 b a c | swe_39 c a b | swe_50 a b c | swe_35 b c a | swe_75 b a c
rep 2: swe_39 c b a | swe_35 b c a | swe_21 c a b | swe_75 b a c | swe_50 b c a | swe_29 c a b
rep 3: swe_50 a c b | swe_35 c a b | swe_75 c a b | swe_29 b c a | swe_39 b c a | swe_21 a b c
```

Runs are never reordered because of a result. A rerun (protocol § 6) takes its original's place, immediately after it.

## 6. Execution, in order

**Step 0, per task: model-free, $0, reads outcomes only.**
1. Pull the image by digest.
2. Run `localize.py`, then `localize.py --arm c`.
3. Check `oracle` = 1 and `nop` = 0.
4. Run `probes.sh` for arms a, b and c; every probe must pass.

A failure is an instrument failure, and the task is replaced (§ 2).

**Step 0b, per task: arm C's repository configuration.** Done under M4: the six entries, each command run on its frozen base (S4). Commands, evidence, timings and base failures are in `measurement-tool.md`.

**The 54 runs.** The runner lives outside the repository, as in Stage 1: `stage2/run_arm.sh <task> <arm> <rep>`. It is Stage 1's `run_arm.sh` with the task as a parameter, the Stage 2 ledger and policy, a schedule-hash check, and the verifier trial moved to `stage2/sealed/<job>/`. Per run:
1. budget check;
2. one attempt;
3. the independent verifier trial;
4. accounting;
5. the ledger record;
6. a secret scan;
7. for arm C, `provenance.py`.

**After a task's 9 runs.**
1. Build the evidence bundles mechanically (protocol § 5).
2. Run one fresh, tool-less reviewer session with the rubric (protocol § 5); keep its stream-json transcript and check `tools: []`, `mcp_servers: []` and no `tool_use`.
3. Save its JSON verbatim and record its sha256 in the ledger notes.
4. Only then join the sealed verifier results.

## 7. #458: resolved for Stage 2 by detection

| | |
|---|---|
| risk | the spec CR is identified by an agent-written title, so a mistitle or a rename could move a measurement boundary |
| evidence | in all 4 arm C calibration runs the spec CR was opened as `Spec: #1 …` on head `spec/1`, and no PR was retitled. `provenance.py` passes on all four |
| control | `provenance.py` after every arm C run catches: a spec title whose head disagrees, a `spec/<n>` head without its title, any title edit during the run (even one later restored) or a final title that differs from the opening one, a PR with no recorded opening, and two spec CRs for the seed. It reads the stub's per-PR `journal.jsonl`; a run that ended before any `gh` write has no journal and is checked against the state alone. Ten regression checks are in `tests/test_stage1.py` |
| consequence | a finding classifies the run `tool_defect`: kept, excluded, and the stage pauses for a ruling. It can cost a run. It cannot silently mislabel one |
| not done | prevention. Fixing the identity at opening is a behaviour change, so it waits for a v3 (#458 stays open) |

## 8. Remaining risks

1. **Webclients: changed workspaces only.** Arm C's test command for swe_50 and swe_75 runs the `test` script of each workspace changed since the base (`yarn workspaces foreach --since=<base>`), not of the workspaces that depend on it. A change that breaks only a dependent workspace passes arm C's suite. On an unchanged base it selects nothing and exits 0.
2. **Webclients' suite, if it grows.** Yarn 4.5.3's `foreach` stops at the first failing workspace. The full suite takes 59 minutes on swe_50's base and fails there already (26 of 680 suites; karma cannot start a browser). On swe_75's base a jest worker was killed at 8 GB. A run whose change touches many workspaces can be slow or stop early; that is the configuration's behaviour, recorded, not fixed.
3. **Base failures in the public suites (S4).** ansible: 282 failed / 71 errors (swe_29), 475 / 412 (swe_35); navidrome: two taglib specs on both bases, one model spec on swe_39. Arm C's agent sees these on the unmodified base too.
4. **Arm C cost variance.** One swe_11 run cost $1.24 API-equivalent, and larger repositories may cost more. The $5 per-run limit ends such a run as `budget`, which is a valid outcome and is not rerun.
5. **Blind review: residual limits.** The reviewer now has no tool, so it cannot reach `sealed/` (M3+). What remains: the bundle is built by the operator, who is not blind (6), and arm masking is only partial (protocol § 5).
6. **The operator is not blind.** I run the stage and see rewards. Bundles are built from a fixed file list, so the operator chooses no bundle content.
7. **Wall time about 15 h, sequential**, under amd64 emulation. A host interruption is `infrastructure`, rerun at most twice.
8. **Host disk.** The six images are pulled; 109 GiB was free after Step 0. Runs keep the 30 GiB floor (protocol § 9, host): a run that would cross it is not started, and the stage stops for a report.
9. **Judge stochasticity.** The #451 replay showed 72–73 of 75 agreement. No audit is declared, so the official judge metrics are reported as they are.
10. **Expected and reported, not fixed:**
   - policy 2's asymmetry;
   - its `protocol_failure` on a refused question with no single recommendation (#454);
   - coverage gaps of the #456 kind.
11. **The verifier is upstream's.** Its validity on these tasks rests on Step 0's oracle = 1 and nop = 0, which all six showed.
12. **Two instrument revisions in one stage.** Run 1 (arm A) is under v2 and the rest under v2.1. The changed line is reached only by arm C, after its loop, so run 1's path is the same under both revisions. Every run records which revision it ran under.
13. **Latent failure paths, audited and not changed** (`measurement-tool.md` § v2.1): a genuine failure of `submit.py extract` (arms A and B), of the holder's forge reads, or of arm C's submission read ends the run as `infrastructure` with no driver record. A failed arm B pre-approval check would misreport `protocol_compliance`. None of these turns a failure into a success.

## 9. Asked for approval

| # | item | state |
|---|---|---|
| M4 | arm C configuration for the six tasks | done (2026-12-06): six entries, S4 on every base, diff in `measurement-tool.md` |
| Step 0 | instrument check | done (2026-12-06): all six passed, no replacement, zero paid model calls |
| v2.1 | corrective revision after run 2's `tool_defect` (maintainer ruling, 2026-12-06) | **asked**: the one-line fix, its regression evidence and the tag `hil-bench-mt-v2.1-s2ready`. Stage 2 stays paused until it is approved |
| **runs** | **the 54 runs** | **asked**: run § 6 in the § 5 order under the § 4 caps. Not started; needs the maintainer's separate approval |
