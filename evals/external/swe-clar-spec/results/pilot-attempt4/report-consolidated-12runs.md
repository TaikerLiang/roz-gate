# #479 SWE-Clar specification pilot: consolidated report, all 12 runs (revision 7)

Local only. Written 2026-12-28 from the sealed evidence under `~/.cache/roz-gate-research/479/pilot-attempt4`. It holds no requirement text, RU content, acceptance test, reference-implementation detail or transcript: RU-level results are verdict counts only.

## Scope and provenance

- Protocol revision 7 throughout: protocol digest `26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23`, runtime digest `9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c`. Candidate `claude-sonnet-5-5` (all four arms, `claude -p` 2.1.346 in the pinned task images). Client, Supervisor and Judge `gpt-6-sol` (`codex exec` 0.46.0 in the pinned evaluator image). Rubric v0. Limits unchanged (`limits.json`). No model, question budget, rubric, workflow, tool configuration or judge was changed.
- Runs 01–04 (SWECLAR-020): attempt 4, generated 2026-12-24 from 7abe927 (approval of 2026-12-25, PR #498); report `report.md`, judgments of 2026-12-24.
- Runs 05–12 (SWECLAR-013, SWECLAR-005): generated and judged 2026-12-28 from c9e0f84 (PR #520, an approval-only change: both `approved_by` name the maintainer's 2026-12-28 approval of runs 05–12; digests unchanged; the swe-clar-spec code is identical to 7abe927). Same `--out`, frozen order (the named run was the next eligible each time, 01–04 verified sealed and standing), one process, serially, driver `preflight-tools/run_pilot4b.sh` (= `run_pilot4.sh` with the worktree path changed), sequence `seq_0512.sh` and `judge_0512.sh`; logs `../attempt4-generate-0512.log`, `../attempt4-judge-0512.log`.
- Arms: A = Direct, B = Native Clarify, C = Full Roz Gate (forge-free `/roz-gate:intake` + `/roz-gate:spec` v2.27.0), O = Oracle (a reference, not a competitor).
- Judging: every run judged once with the unchanged judge; the three arm C runs (03, 07, 09), which did not complete, were judged with `--explicit` as attempt 4 judged 03. All 12 judgments are valid, under the report's counting conditions (rubric v0, gpt-6-sol, both approved digests). No exploratory judgment.
- Stop conditions: none fired. No integrity violation, no infrastructure outcome, no budget refusal, no unobserved usage, no cleanup failure, no retry, no extra run.
- The tool's own 12-run report (`spec_eval.py report`): `report-12runs.md`. Per-run figures as JSON: `consolidated-12runs.json` (script `preflight-tools/consolidate_12.py`, reads sealed files only).
- Offline Langfuse payloads for all 12 runs and 12 judgments: `langfuse-export-12runs/` (sent nowhere; `langfuse-export/` with its `sent.json` for 01–04 is untouched).

## Per run

| run | task | arm | outcome (reason; terminal class) | questions | candidate calls | candidate cost USD | candidate tokens in / out / cache read / cache write | evaluator calls | evaluator tokens in / out | judge tokens in / out | run wall s | judgment (validity, explicit) | RU verdicts (n units) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 01-SWECLAR-020-O-r1 | SWECLAR-020 | O | completed | - | 1 | 0.136 | 4 / 8,067 / 37,140 / 20,748 | 0 | 0 / 0 | 15,691 / 3,809 | 59 | J-20261224T164628Z-f9d554e4 (valid) | correct 5 · incorrect 1 (6) |
| 02-SWECLAR-020-B-r1 | SWECLAR-020 | B | completed | 1 | 2 | 0.147 | 10 / 4,411 / 111,082 / 17,619 | 2 | 39,708 / 1,275 | 12,783 / 2,529 | 61 | J-20261224T164655Z-4f69ecc9 (valid) | correct 2 · partial 4 (6) |
| 03-SWECLAR-020-C-r1 | SWECLAR-020 | C | dialogue_ended (terminal_error; client.question_limit) | 8 (intake 5, spec 3) | 10 | 7.083 | 42 / 9,931 / 444,564 / 65,584 | 16 | 359,727 / 5,435 | 20,456 / 3,584 | 1590 | J-20261224T164715Z-f49bc903 (valid, explicit) | correct 3 · partial 3 (6) |
| 04-SWECLAR-020-A-r1 | SWECLAR-020 | A | completed | - | 1 | 0.162 | 8 / 8,942 / 87,429 / 25,395 | 0 | 0 / 0 | 15,715 / 2,473 | 73 | J-20261224T164739Z-c9cd33e9 (valid) | partial 3 · incorrect 3 (6) |
| 05-SWECLAR-013-O-r1 | SWECLAR-013 | O | completed | - | 1 | 0.152 | 6 / 7,262 / 42,535 / 30,216 | 0 | 0 / 0 | 11,564 / 2,434 | 62 | J-20261228T132850Z-c04af7e7 (valid) | correct 5 (5) |
| 06-SWECLAR-013-B-r1 | SWECLAR-013 | B | completed | 4 | 5 | 0.270 | 22 / 4,613 / 175,706 / 15,262 | 8 | 92,133 / 2,781 | 8,758 / 1,962 | 99 | J-20261228T132907Z-9000ed5f (valid) | correct 4 · partial 1 (5) |
| 07-SWECLAR-013-C-r1 | SWECLAR-013 | C | dialogue_ended (terminal_error; client.question_limit) | 8 (intake 4, spec 4) | 10 | 6.254 | 46 / 10,729 / 598,746 / 20,319 | 18 | 238,322 / 5,031 | 16,778 / 2,874 | 471 | J-20261228T132922Z-ba3e9d07 (valid, explicit) | correct 5 (5) |
| 08-SWECLAR-013-A-r1 | SWECLAR-013 | A | completed | - | 1 | 0.151 | 6 / 9,961 / 54,348 / 18,236 | 0 | 0 / 0 | 13,031 / 2,775 | 79 | J-20261228T132941Z-574a27bb (valid) | correct 1 · incorrect 4 (5) |
| 09-SWECLAR-005-C-r1 | SWECLAR-005 | C | dialogue_ended (terminal_error; client.contract_conflict) | 8 (intake 4, spec 3) | 9 | 6.518 | 64 / 14,494 / 965,095 / 47,040 | 20 | 313,585 / 7,352 | 20,605 / 2,301 | 1044 | J-20261228T133001Z-c3e6e9c1 (valid, explicit) | partial 4 · incorrect 1 (5) |
| 10-SWECLAR-005-A-r1 | SWECLAR-005 | A | completed | - | 1 | 0.095 | 8 / 5,278 / 76,532 / 13,717 | 0 | 0 / 0 | 10,443 / 2,452 | 53 | J-20261228T133018Z-9ff064ff (valid) | partial 4 · incorrect 1 (5) |
| 11-SWECLAR-005-O-r1 | SWECLAR-005 | O | completed | - | 1 | 0.140 | 10 / 8,099 / 115,406 / 18,952 | 0 | 0 / 0 | 11,800 / 2,683 | 66 | J-20261228T133040Z-f316a4ce (valid) | correct 3 · partial 2 (5) |
| 12-SWECLAR-005-B-r1 | SWECLAR-005 | B | completed | 2 | 3 | 0.158 | 12 / 4,103 / 102,173 / 13,138 | 4 | 50,879 / 1,190 | 9,137 / 2,613 | 63 | J-20261228T133100Z-093d2157 (valid) | correct 2 · partial 3 (5) |

## By arm (n = 3 runs per arm, one per task)

| arm | runs | outcomes | questions (B/C runs) | candidate calls | candidate cost USD | evaluator tokens (dialogue) | judge tokens | evaluator est. USD | run wall s (sum; min–max) | RU verdicts: correct / partial / incorrect / missing (units) |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 3 | completed 3 | - | 3 | 0.407 | 0 | 46,889 | 0.16 | 205; 53–79 | 1 / 7 / 8 / 0 (16) |
| B | 3 | completed 3 | 020: 1, 013: 4, 005: 2 | 10 | 0.575 | 187,966 | 37,782 | 0.55 | 223; 61–99 | 8 / 8 / 0 / 0 (16) |
| C | 3 | dialogue_ended 3 | 020: 8, 013: 8, 005: 8 | 29 | 19.856 | 929,452 | 66,598 | 2.20 | 3105; 471–1590 | 8 / 7 / 1 / 0 (16) |
| O | 3 | completed 3 | - | 3 | 0.429 | 0 | 47,981 | 0.17 | 187; 59–66 | 13 / 2 / 1 / 0 (16) |

## By task (n = 4 runs per task, one per arm)

| task | runs | outcomes | questions (B/C runs) | candidate calls | candidate cost USD | evaluator tokens (dialogue) | judge tokens | evaluator est. USD | run wall s (sum; min–max) | RU verdicts: correct / partial / incorrect / missing (units) |
|---|---|---|---|---|---|---|---|---|---|---|
| SWECLAR-020 | 4 | completed 3, dialogue_ended 1 | B 1, C 8 | 14 | 7.528 | 406,145 | 77,040 | 1.12 | 1783; 59–1590 | 10 / 10 / 4 / 0 (24) |
| SWECLAR-013 | 4 | completed 3, dialogue_ended 1 | B 4, C 8 | 17 | 6.827 | 338,267 | 60,176 | 0.94 | 711; 62–471 | 15 / 1 / 4 / 0 (20) |
| SWECLAR-005 | 4 | completed 3, dialogue_ended 1 | B 2, C 8 | 14 | 6.911 | 373,006 | 62,034 | 1.02 | 1226; 53–1044 | 5 / 13 / 2 / 0 (20) |

## Arm x task: RU verdicts correct / partial / incorrect (units), n = 1 per cell

| arm | SWECLAR-020 | SWECLAR-013 | SWECLAR-005 |
|---|---|---|---|
| A | 0 / 3 / 3 (6) | 1 / 0 / 4 (5) | 0 / 4 / 1 (5) |
| B | 2 / 4 / 0 (6) | 4 / 1 / 0 (5) | 2 / 3 / 0 (5) |
| C | 3 / 3 / 0 (6) * | 5 / 0 / 0 (5) * | 0 / 4 / 1 (5) * |
| O | 5 / 0 / 1 (6) | 5 / 0 / 0 (5) | 3 / 2 / 0 (5) |

\* run did not complete (dialogue_ended); judged with --explicit.

## Totals

- All 12 runs: candidate $21.266; evaluator 1,261,115 in + 55,553 out = 1,316,668 tokens (0 cached) ≈ $3.08 at $2/M in, $10/M out; run wall 3720 s; judge wall 208 s.
- Runs 05–12 only (this session): candidate $13.738; evaluator 833,483 tokens ≈ $1.96; run wall 1937 s; judge wall 128 s.

Evaluator USD is an estimate: codex reports no cost; tokens × the maintainer's gpt-6-sol price ($2/M input, $0.20/M cached input, $10/M output; no cached input was reported). Candidate USD is the CLI's `total_cost_usd` estimate at API prices. Run wall is the run manifest's ended − started (whole seconds); the ledger's `pilot_wall_seconds` is the sum of the calls' measured wall seconds (3,866.8 s including judgments).

## Pilot ledger after 12 runs and 12 judgments (one root)

| limit | used | limit | remaining |
|---|---|---|---|
| pilot_candidate_calls | 45 | 66 | 21 |
| pilot_evaluator_calls | 68 | 288 | 220 |
| pilot_judgments | 12 | 15 | 3 |
| pilot_wall_seconds | 3,866.8 | 57,600 | 53,733.2 |
| pilot_candidate_cost_usd | 21.27 | 100 | 78.73 |
| pilot_evaluator_tokens | 1,316,668 | 11,000,000 | 9,683,332 |

Unobserved calls: 0 on every limit.

## Preliminary trends (n = 1 per arm × task cell; descriptive only)

These are observations of a three-task, k = 1 development pilot. They support no claim that any arm is better than another, and no score combines them.

- **Completion.** A, B and O completed on all three tasks (9/9). C completed on none (0/3): all three ended `dialogue_ended` / `terminal_error` before the spec session's review round. Two hit the Client question limit (`client.question_limit`, runs 03 and 07); one ended on a Supervisor `contract_conflict` finding at its 8th question (run 09).
- **Question count.** B asked 1, 4 and 2 questions (020, 013, 005). C used the full budget of 8 each time, 4–5 of them in the intake session (including story-confirmation turns, observations.md § 2 for run 03), leaving 3–4 for the spec session.
- **Requirement coverage (RU verdict counts).** Over 16 units per arm: O 13 correct / 2 partial / 1 incorrect; B 8 / 8 / 0; C 8 / 7 / 1 (from unfinished drafts); A 1 / 7 / 8. No unit was judged missing. Task variation is large: SWECLAR-013 drew the most `correct` verdicts across arms (15/20) and SWECLAR-005 the most `partial` (13/20). B drew fewer `incorrect` verdicts than A on every task (0 vs 3, 4, 1); C fewer on 020 and 013 and as many on 005 (1 vs 1). Whether any of this holds beyond k = 1 is open.
- **Token usage.** Candidate tokens are dominated by cache reads (37k–965k per run). C read 444k–965k cache tokens per run, against 37k–176k for A, B and O. Evaluator dialogue tokens: C 929k (83 % of 1.12M), B 188k, A and O none (no dialogue). Judge tokens are similar across arms (12–24k per judgment).
- **Cost.** Candidate: C $6.25–7.08 per run ($19.86 of $21.27, 93 %); A, B and O $0.09–0.27 per run. Evaluator: about $3.08 in all, of which C about $2.20.
- **Execution time.** A, B and O ran 53–99 s per run. C ran 471–1,590 s: run 03 includes the 20-minute ScheduleWakeup wait (below); run 09's call 6 took 482 s with no wake-up. Judgments took 11.5–24 s each.

## Measurement limitations

1. **Judge discrepancies recorded, the judge not recalibrated** (maintainer's instruction, 2026-12-28). From the attempt-4 manual review (`../pilot-attempt4-review/observations.md`):
   - Visibility labels: the report counts each unit's upstream `benchmark_visibility` (every unit "hidden"), while the task-selection rationale counts `source_visibility` (for SWECLAR-020, two units are restated in the public project README). "hidden" in every table above means not injected into the benchmark's intake, not unknowable from the source. The same holds for 013 and 005; not re-examined per unit.
   - An unfinished arm C specification is judged as it stands: when the question limit ends the dialogue before the review round, `spec-status.md` still lists questions as unresolved that were already folded into the specification, and the judge reads this as a contradiction (run 03). Runs 07 and 09 ended the same way (before the review round) and are subject to the same effect; their judgments were not manually reviewed.
   - The judge's verdicts were not manually verified for runs 05–12. Single judgment per run; no inter-judge or repeat-judgment agreement was measured.
2. **Arm C never completed.** Its three verdict sets come from drafts judged with `--explicit`; they are not comparable to a completed specification's, and C's coverage, cost and time are those of a workflow stopped by the question budget or a terminal Supervisor finding, not of the full workflow.
3. **ScheduleWakeup (run 03 only).** Candidate call 7 scheduled a 1,200 s wake-up while background seats ran; `claude -p` stayed alive about 20 minutes and the wake-up prompt became a new turn (observations.md § 3). Run 03's wall time (1,590 s) and call 7's cost include it. No ScheduleWakeup tool use occurred in any other run (checked in every candidate call's events, runs 01–12). Several arm C calls emit more than one `result` event (background seats); the adapter reads the last.
4. **Execution time on a shared host.** Runs 05–12 ran while other agents could run repository test suites (CPU only, no model calls) on the same host; the replay job that was running during the readiness check was to be finished before "go", not verified. Runs 01–04 ran on 2026-12-24 under different host load. Wall times include provider latency and are single samples.
5. **Opus attempts 1–3 are not comparable.** Attempts 1–3 (`../pilot`, `../pilot-attempt2`, `../pilot-attempt3`) ran the candidate on `claude-opus-5-5` (and attempt 2 the evaluator on `gpt-5.6-luna`) under revisions 4–5 with a different arm C; they are kept and disclosed and are neither pooled with nor compared to these 12 runs.
6. **Design limits.** k = 1 per cell, three tasks, one Claude model, one evaluator model. Task SWECLAR-013 has one behaviour of one unit excluded from ground-truth correctness (task-selection.json `judgment_scope`, undefined behaviour); SWECLAR-020 has one known tension recorded and judged normally. Unit counts differ by task (6, 5, 5). Candidate cost is the CLI's own estimate; evaluator cost is derived from tokens and a price, not billed figures.
7. **Approval record.** The frozen README's attempt-4 text still says runs 05–12 are not started (frozen, not edited); the approval of runs 05–12 is `approved_by` at c9e0f84 (PR #520). Run manifests 05–12 record that approval text; runs 01–04 record the 2026-12-25 text.

## Disk

`/System/Volumes/Data`: 216 GiB free before runs 05–12 (12:55 UTC) and 216 GiB free after judging (13:31 UTC). No image pulled or built; no `docker prune`; nothing deleted. No container from any spec479 image remains.
