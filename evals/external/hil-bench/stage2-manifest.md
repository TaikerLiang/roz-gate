# Stage 2 execution manifest (#439): awaiting the maintainer's approval

**Status.** Nothing in this manifest has run. No held-out task has been localized, pulled or executed. The maintainer approves this manifest, or names what to change, before the first command in § 6.

The protocol is `stage2-protocol.md`. Its rulings (D1–D5, M1–M3, 2026-12-06) are in its § 9.

## 1. Pinned revisions

| input | pin | how it is enforced |
|---|---|---|
| measurement tool | v2 `ef8b8e1` (tag `hil-bench-mt-v2`), plus the configuration-only amendment of `measurement-tool.md` (tag `hil-bench-mt-v2-s2pins`, set on this PR's merge commit) | the run manifest's code hashes: every hashed file is byte-identical to v2 |
| Roz Gate (arm C) | v2.23.0 = `83a4c81e7c4e563c8ed5c92a2544fa0f9294e2c8`; the tag resolves to it locally and on origin | `manifest_drift` refuses any other plugin commit |
| coding model | `anthropic/claude-haiku-5-5`, Claude Code 2.1.333 | `manifest_drift` |
| Harbor | 0.27.0 | `manifest_drift` |
| judge | `gpt-4.1-mini-2025-04-14` via `judge_proxy.py`, temperature 0.05, 120 calls per run, 200,000 request bytes, 512 completion tokens | `manifest_drift` against `pins.json` and the budget policy |
| sidecar image | `hil-bench@sha256:702628a9…` | `manifest_drift` |
| upstream tasks | `hilbenchauthors/hil-bench@c5a656e` | local checkout HEAD |
| task images | the six digests in `pins.json` (M1) | `manifest_drift` |
| run order | `stage2-schedule.jsonl`, sha256 `53c3ed9aefbf82dc21efecfffd09cdab562ab2f2c53900064fc59e70a0a0a043` | this hash, checked by the runner before each run |
| reviewer rubric | `stage2-review-rubric.md`, sha256 `528a51051201d574884f119ffedb19f84dc28e787f8ba065801361c6b7fcb7be` | checked before each review |
| provenance check | `provenance.py`, sha256 `56e9e53171ade0451c70d028aae8e430e253d1cc9e8680d822581d7b48d2fb6f` | |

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
- **Exposure, checked 2026-12-06:**
  - no job, task copy, localization, probe or log exists for any of them;
  - no image is pulled;
  - no session transcript of this project ever read a path inside their task directories (instruction, registry, patch, tests);
  - their only mentions in the repository and the tracker are this protocol's task list.
- **The contacts that did happen:**
  - `select_tasks.py`'s size-only scan over every upstream task;
  - one read of each `task.toml` for its image digest.
- **Replacement** happens only for an instrument failure in § 6 Step 0. It takes the next index in the same repository's queue: ansible 62, navidrome 79, webclients 86.

## 3. Isolation

- **Already in place.** README § Trust boundary, closed by `localize.py` for every task copy:
  - allowlisted egress;
  - no judge credential in the agent;
  - no shared log volume;
  - the metrics tool stripped from the sidecar;
  - the judge key held only by the `judge` service;
  - the forge outside the agent container.

  Every edit asserts the upstream text it replaces, so a differing task stops at localization.
- **Not yet shown for these tasks.** `probes.sh` (O1–O5, S1–S4, N0–N6, J1, G1–G3, R1) has red-proofed the four development tasks only. § 6 Step 0 runs it on each held-out task first.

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

**Step 0b, per task: arm C's repository configuration (blocked, see M4 in § 9).**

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
2. Run one fresh reviewer sub-agent with the rubric.
3. Save its JSON verbatim and record its sha256 in the ledger notes.
4. Only then join the sealed verifier results.

## 7. #458: resolved for Stage 2 by detection

| | |
|---|---|
| risk | the spec CR is identified by an agent-written title, so a mistitle or a rename could move a measurement boundary |
| evidence | in all 4 arm C calibration runs the spec CR was opened as `Spec: #1 …` on head `spec/1`, and no PR was retitled. `provenance.py` passes on all four |
| control | `provenance.py` after every arm C run catches: a spec title whose head disagrees, a `spec/<n>` head without its title, any title edit during the run (even one later restored) or a final title that differs from the opening one, a PR with no recorded opening, and two spec CRs for the seed. It reads the stub's per-PR `journal.jsonl`. Eight regression checks are in `tests/test_stage1.py` |
| consequence | a finding classifies the run `tool_defect`: kept, excluded, and the stage pauses for a ruling. It can cost a run. It cannot silently mislabel one |
| not done | prevention. Fixing the identity at opening is a behaviour change, so it waits for a v3 (#458 stays open) |

## 8. Remaining risks

1. **Arm C cannot run a held-out task yet (M4).** `harbor_agents.task_name` refuses a task with no `arm_c_config.json` entry, and the file holds only swe_4/11/31/49. README's pre-Stage-2 checklist already required each task's public test command to be run on its frozen base (S4); only swe_11 did that. See § 9.
2. **Localization may fail on a held-out layout.** `localize.py`'s asserted edits were written against four tasks. That is an instrument failure leading to replacement, and navidrome has two spare indexes.
3. **Arm C cost variance.** One swe_11 run cost $1.24 API-equivalent, and larger repositories may cost more. The $5 per-run limit ends such a run as `budget`, which is a valid outcome and is not rerun.
4. **The blind review is procedural, not technical.** The reviewer gets the bundle inline and is told to read nothing else. A sub-agent has file tools, so access to `sealed/` is not physically prevented. Mitigation: the reviewer's answer is checked for any mention of a reward or a test result before it is frozen.
5. **The operator is not blind.** I run the stage and see rewards. Bundles are built from a fixed file list, so the operator chooses no bundle content.
6. **Wall time about 15 h, sequential**, under amd64 emulation. A host interruption is `infrastructure`, rerun at most twice.
7. **Judge stochasticity.** The #451 replay showed 72–73 of 75 agreement. No audit is declared, so the official judge metrics are reported as they are.
8. **Expected and reported, not fixed:**
   - policy 2's asymmetry;
   - its `protocol_failure` on a refused question with no single recommendation (#454);
   - coverage gaps of the #456 kind.
9. **The verifier is upstream's.** Its validity on these tasks rests on Step 0's oracle = 1 and nop = 0.

## 9. Asked for approval

| # | item | proposal |
|---|---|---|
| **M4** | arm C configuration for the six tasks | Add six `arm_c_config.json` entries, written by hand from each repository's public conventions at the task's base commit, exactly as decision 1 did for the development tasks: Makefile and package scripts, never the instruction, registry, patch or hidden tests. Then run each command once on the frozen base, model-free (S4), and record its time and the base's own failures. **This changes a file the run manifest hashes, so it is beyond M1's pins-only amendment and needs its own ruling.** Open sub-question: webclients' root Jest command is still the maintainer's to confirm (README, swe_31) |
| Step 0 | instrument check | run § 6 Step 0 on the six tasks ($0, model-free) |
| runs | the 54 runs | after M4 and Step 0 pass, run § 6 under the § 4 caps |
