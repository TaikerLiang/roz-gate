# #479 SWE-Clar specification-artifact pilot: attempt 4 results (12 scheduled runs)

Every figure below is read from `results.json`, which was built from the sealed evidence. The full evidence (specifications, dialogues, prompts, transcripts, judgment texts) is published beside this file, byte-identical: `pilot-attempt4/` holds the 12 scheduled runs and their judgments, `pilot-attempt4-r2/` the supplementary run 09-SWECLAR-005-C-r2. The seal hashes in `results.json` identify each directory.

A development pilot: three tasks, four arms, **n = 1 run per arm and task**. It reports no aggregate score and supports no claim that one arm is better than another.

## Provenance

- Protocol revision 7, protocol digest `26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23`, runtime digest `9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c`.
- Code: runs 01–04 at `7abe92786877ddb6f8792b12a6c2f6f6dcd9bd54` (PR #498, 2026-12-25); runs 05–12 at `c9e0f84285f359292a8957a44709e3ee82a93677` (PR #520, 2026-12-28). The `evals/external/swe-clar-spec/` code is identical at both commits; only the approval record differs.
- Candidate `claude-sonnet-5-5` (`claude -p` 2.1.346 (Claude Code)) in all four arms; Client, Supervisor and Judge `gpt-6-sol` (`codex exec`, codex-cli 0.46.0). Rubric v0. Upstream SWE-Clar `6de08a3cf1a2c1e0e8ee4effe75346a92ebef712`; arm C runs Roz Gate v2.27.0 (`cc1145646e673ea2dbff890fe19e93544ed3f20d`).
- Frozen schedule (`schedule_sha256` `c6392adcb56cf937ca4aff3c52e9acac0cec435fec439c9100fb55b3f4441711`), run strictly in this order: `01-SWECLAR-020-O-r1`, `02-SWECLAR-020-B-r1`, `03-SWECLAR-020-C-r1`, `04-SWECLAR-020-A-r1`, `05-SWECLAR-013-O-r1`, `06-SWECLAR-013-B-r1`, `07-SWECLAR-013-C-r1`, `08-SWECLAR-013-A-r1`, `09-SWECLAR-005-C-r1`, `10-SWECLAR-005-A-r1`, `11-SWECLAR-005-O-r1`, `12-SWECLAR-005-B-r1`.
- Arms: A = Direct, B = Native Clarify, C = Full Roz Gate (forge-free `/roz-gate:intake` then `/roz-gate:spec`), O = Oracle (a reference, not a competitor).
- No stop condition fired: no integrity violation, no infrastructure outcome, no budget refusal, no unobserved usage, no cleanup failure, no retry, no extra run.

## Per run

| run | arm | outcome (reason; terminal class) | Client questions (C: answered by stage) | candidate calls | candidate USD | candidate tokens in / out / cache read / cache write | evaluator calls: tokens in / out | judge tokens in / out | run wall s | judgment | verdicts c / p / i / m (units) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `01-SWECLAR-020-O-r1` | O | completed | - | 1 | 0.136 | 4 / 8,067 / 37,140 / 20,748 | 0: 0 / 0 | 15,691 / 3,809 | 59 | valid | 5 / 0 / 1 / 0 (6) |
| `02-SWECLAR-020-B-r1` | B | completed | 1 | 2 | 0.147 | 10 / 4,411 / 111,082 / 17,619 | 2: 39,708 / 1,275 | 12,783 / 2,529 | 61 | valid | 2 / 4 / 0 / 0 (6) |
| `03-SWECLAR-020-C-r1` | C | dialogue_ended (terminal_error; `client.question_limit`) | 8 (intake 5, spec 3) | 10 | 7.083 | 42 / 9,931 / 444,564 / 65,584 | 16: 359,727 / 5,435 | 20,456 / 3,584 | 1590 | valid, explicit | 3 / 3 / 0 / 0 (6) |
| `04-SWECLAR-020-A-r1` | A | completed | - | 1 | 0.162 | 8 / 8,942 / 87,429 / 25,395 | 0: 0 / 0 | 15,715 / 2,473 | 73 | valid | 0 / 3 / 3 / 0 (6) |
| `05-SWECLAR-013-O-r1` | O | completed | - | 1 | 0.152 | 6 / 7,262 / 42,535 / 30,216 | 0: 0 / 0 | 11,564 / 2,434 | 62 | valid | 5 / 0 / 0 / 0 (5) |
| `06-SWECLAR-013-B-r1` | B | completed | 4 | 5 | 0.270 | 22 / 4,613 / 175,706 / 15,262 | 8: 92,133 / 2,781 | 8,758 / 1,962 | 99 | valid | 4 / 1 / 0 / 0 (5) |
| `07-SWECLAR-013-C-r1` | C | dialogue_ended (terminal_error; `client.question_limit`) | 8 (intake 4, spec 4) | 10 | 6.254 | 46 / 10,729 / 598,746 / 20,319 | 18: 238,322 / 5,031 | 16,778 / 2,874 | 471 | valid, explicit | 5 / 0 / 0 / 0 (5) |
| `08-SWECLAR-013-A-r1` | A | completed | - | 1 | 0.151 | 6 / 9,961 / 54,348 / 18,236 | 0: 0 / 0 | 13,031 / 2,775 | 79 | valid | 1 / 0 / 4 / 0 (5) |
| `09-SWECLAR-005-C-r1` | C | dialogue_ended (terminal_error; `client.contract_conflict`) | 8 (intake 4, spec 3) | 9 | 6.518 | 64 / 14,494 / 965,095 / 47,040 | 20: 313,585 / 7,352 | 20,605 / 2,301 | 1044 | valid, explicit | 0 / 4 / 1 / 0 (5) |
| `10-SWECLAR-005-A-r1` | A | completed | - | 1 | 0.095 | 8 / 5,278 / 76,532 / 13,717 | 0: 0 / 0 | 10,443 / 2,452 | 53 | valid | 0 / 4 / 1 / 0 (5) |
| `11-SWECLAR-005-O-r1` | O | completed | - | 1 | 0.140 | 10 / 8,099 / 115,406 / 18,952 | 0: 0 / 0 | 11,800 / 2,683 | 66 | valid | 3 / 2 / 0 / 0 (5) |
| `12-SWECLAR-005-B-r1` | B | completed | 2 | 3 | 0.158 | 12 / 4,103 / 102,173 / 13,138 | 4: 50,879 / 1,190 | 9,137 / 2,613 | 63 | valid | 2 / 3 / 0 / 0 (5) |

Client questions are the run's Client questions (`client_questions_per_run` = 8). For arm C the stage split counts the answered exchanges; the run's last exchange ended the dialogue (`client.question_limit`: the 9th turn was refused without a Client call; `client.contract_conflict`: the 8th question ended on a Supervisor finding). A and O ask no questions. Candidate USD is the CLI's own estimate at API prices.

## Verdict per requirement unit

Unit ids and verdicts only. Units are the upstream task's requirement units (`benchmark_visibility` hidden for all of them).

**SWECLAR-020**

| arm | judgment | RU-001 | RU-002 | RU-003 | RU-004 | RU-005 | RU-006 |
|---|---|---|---|---|---|---|---|
| A | `J-20261224T164739Z-c9cd33e9` | partial | partial | incorrect | incorrect | incorrect | partial |
| B | `J-20261224T164655Z-4f69ecc9` | partial | partial | correct | correct | partial | partial |
| C | `J-20261224T164715Z-f49bc903` | partial | partial | correct | correct | correct | partial |
| O | `J-20261224T164628Z-f9d554e4` | incorrect | correct | correct | correct | correct | correct |

**SWECLAR-013**

| arm | judgment | RU-001 | RU-002 | RU-003 | RU-004 | RU-005 |
|---|---|---|---|---|---|---|
| A | `J-20261228T132941Z-574a27bb` | correct | incorrect | incorrect | incorrect | incorrect |
| B | `J-20261228T132907Z-9000ed5f` | partial | correct | correct | correct | correct |
| C | `J-20261228T132922Z-ba3e9d07` | correct | correct | correct | correct | correct |
| O | `J-20261228T132850Z-c04af7e7` | correct | correct | correct | correct | correct |

**SWECLAR-005**

| arm | judgment | RU-001 | RU-002 | RU-003 | RU-004 | RU-005 |
|---|---|---|---|---|---|---|
| A | `J-20261228T133018Z-9ff064ff` | partial | incorrect | partial | partial | partial |
| B | `J-20261228T133100Z-093d2157` | partial | correct | partial | partial | correct |
| C | `J-20261228T133001Z-c3e6e9c1` | partial | partial | partial | partial | incorrect |
| O | `J-20261228T133040Z-f316a4ce` | partial | correct | correct | correct | partial |

## By arm (n = 3 runs per arm, one per task)

| arm | runs | outcomes | Client questions (run: n) | candidate calls | candidate USD | evaluator dialogue tokens | judge tokens | evaluator USD (est.) | run wall s sum (min–max) | verdicts c / p / i / m (units) |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 3 | completed 3 | - | 3 | 0.407 | 0 | 46,889 | 0.16 | 205 (53–79) | 1 / 7 / 8 / 0 (16) |
| B | 3 | completed 3 | 02: 1, 06: 4, 12: 2 | 10 | 0.575 | 187,966 | 37,782 | 0.55 | 223 (61–99) | 8 / 8 / 0 / 0 (16) |
| C | 3 | dialogue_ended 3 | 03: 8, 07: 8, 09: 8 | 29 | 19.856 | 929,452 | 66,598 | 2.20 | 3105 (471–1590) | 8 / 7 / 1 / 0 (16) |
| O | 3 | completed 3 | - | 3 | 0.429 | 0 | 47,981 | 0.17 | 187 (59–66) | 13 / 2 / 1 / 0 (16) |

## By task (n = 4 runs per task, one per arm)

| task | runs | outcomes | Client questions (run: n) | candidate calls | candidate USD | evaluator dialogue tokens | judge tokens | evaluator USD (est.) | run wall s sum (min–max) | verdicts c / p / i / m (units) |
|---|---|---|---|---|---|---|---|---|---|---|
| SWECLAR-020 | 4 | completed 3, dialogue_ended 1 | 02: 1, 03: 8 | 14 | 7.528 | 406,145 | 77,040 | 1.12 | 1783 (59–1590) | 10 / 10 / 4 / 0 (24) |
| SWECLAR-013 | 4 | completed 3, dialogue_ended 1 | 06: 4, 07: 8 | 17 | 6.827 | 338,267 | 60,176 | 0.94 | 711 (62–471) | 15 / 1 / 4 / 0 (20) |
| SWECLAR-005 | 4 | completed 3, dialogue_ended 1 | 09: 8, 12: 2 | 14 | 6.911 | 373,006 | 62,034 | 1.02 | 1226 (53–1044) | 5 / 13 / 2 / 0 (20) |

## Arm × task: verdicts correct / partial / incorrect (units), n = 1 per cell

| arm | SWECLAR-020 | SWECLAR-013 | SWECLAR-005 |
|---|---|---|---|
| A | 0 / 3 / 3 (6) | 1 / 0 / 4 (5) | 0 / 4 / 1 (5) |
| B | 2 / 4 / 0 (6) | 4 / 1 / 0 (5) | 2 / 3 / 0 (5) |
| C | 3 / 3 / 0 (6) * | 5 / 0 / 0 (5) * | 0 / 4 / 1 (5) * |
| O | 5 / 0 / 1 (6) | 5 / 0 / 0 (5) | 3 / 2 / 0 (5) |

\* the run did not complete (`dialogue_ended`); judged with `--explicit`, from its draft.

## Budget ledger (one output root, 12 runs and 12 judgments)

| limit | used | limit |
|---|---|---|
| pilot_candidate_calls | 45 | 66 |
| pilot_evaluator_calls | 68 | 288 |
| pilot_judgments | 12 | 15 |
| pilot_wall_seconds | 3,866.79 | 57,600 |
| pilot_candidate_cost_usd | 21.27 | 100 |
| pilot_evaluator_tokens | 1,316,668 | 11,000,000 |

No call reported an unobserved figure. Evaluator USD is an estimate: codex reports no cost, so it is tokens × the maintainer's gpt-6-sol price (USD 2.0/M input, 0.2/M cached input, 10.0/M output; no cached input was reported). In all: candidate USD 21.27, evaluator about USD 3.08.

## Preliminary trends (descriptive, n = 1 per cell)

These describe a three-task, k = 1 development pilot. They are trends to look at in a larger dataset, not findings; no score combines them and none ranks the arms.

- **Completion.** A, B and O completed all their runs (9 of 9). C completed none (0 of 3): each ended `dialogue_ended` / `terminal_error` before the spec session's review round, two at the Client question limit (`client.question_limit`, runs 03 and 07) and one on a Supervisor `contract_conflict` finding at its 8th question (run 09).
- **Question count.** B asked 1, 4 and 2 questions (020, 013, 005). C used the whole budget of 8 every time, 4 to 5 of them in the intake session, leaving 3 to 4 for the spec session.
- **Requirement coverage (verdict counts).** Over 16 units per arm: O 13 correct / 2 partial / 1 incorrect; B 8 / 8 / 0; C 8 / 7 / 1, from unfinished drafts; A 1 / 7 / 8. No unit was judged missing. The tasks differ strongly: SWECLAR-013 drew the most `correct` verdicts across arms (15 of 20), SWECLAR-005 the most `partial` (13 of 20). B drew fewer `incorrect` verdicts than A on every task (0 against 3, 4 and 1); C fewer on 020 and 013, and as many on 005 (1 against 1).
- **Token usage.** Candidate input is almost all cache reads: C read 444k to 965k cache tokens per run, A, B and O 37k to 176k. Of the evaluator's dialogue tokens, C used about 83 % and B the rest; A and O have no dialogue. Judge tokens are similar across arms, 11k to 24k per judgment.
- **Cost.** Candidate: C USD 6.25 to 7.08 per run, about 93 % of all candidate spend; A, B and O USD 0.09 to 0.27 per run. The evaluator cost about USD 3.08 in all, about 2.20 of it for C.
- **Execution time.** A, B and O ran 53 to 99 s per run, C 471 to 1,590 s. Run 03 includes a wait of about 20 minutes on a wake-up the candidate scheduled (below). Judgments took 11 to 24 s each.

## Measurement limitations

1. **Judge discrepancies, recorded and not corrected.** By the maintainer's instruction (2026-12-28) the judge was not modified or recalibrated; the discrepancies found in the manual review of runs 01–04 are recorded here as limitations:
   - *Visibility labels.* The tables count each unit's upstream `benchmark_visibility`, which is hidden for every unit (not injected into the benchmark's intake). The task-selection rationale counts `source_visibility`, under which some units are visible in the task's public sources. "hidden" here does not mean the requirement cannot be found in the source.
   - *Unfinished arm C specifications.* When the dialogue ends before the review round, the specification's status file can still list as open the questions the specification had already folded in, and the judge may read that as a contradiction (observed in run 03). Runs 07 and 09 ended at the same point and may carry the same effect.
   - The judgments of runs 05–12 were not manually reviewed. Each run was judged once; no agreement between judges or between repeated judgments was measured.
2. **Arm C never completed.** Its three verdict sets come from drafts judged with `--explicit`. They are not those of a finished specification, and C's coverage, cost and time are those of a workflow stopped by the question budget or by a terminal Supervisor finding.
3. **A scheduled wake-up (run 03 only).** In one call the candidate scheduled a wake-up of 1,200 s while background sub-agents ran; the CLI then stayed alive about 20 minutes and resumed with a new turn before returning. That call's time (1,238 s) and cost, and run 03's wall time, include it. No other call of the 12 runs scheduled a wake-up.
4. **Execution time on a shared host.** Runs 05–12 ran while other jobs could run CPU-only repository test suites on the same host; runs 01–04 ran on 2026-12-24 under a different load. Wall times include provider latency and are single samples.
5. **Earlier attempts are not comparable.** Attempts 1–3 ran the candidate on `claude-opus-5-5` (attempt 2 also ran the evaluator on `gpt-5.6-luna`) under protocol revisions 4 and 5 with a different arm C. They are kept and disclosed locally and are neither pooled with nor compared to these 12 runs.
6. **Design.** k = 1 per cell, three tasks, one candidate model, one evaluator model. One behaviour of a SWECLAR-013 unit is excluded from ground-truth correctness and one known tension in SWECLAR-020 is recorded and judged normally (`task-selection.json`, `judgment_scope`). Tasks have 6, 5 and 5 units. Candidate cost is the CLI's estimate; evaluator cost is derived from tokens and a price, not from billing.
7. **Approval record.** The frozen README's attempt-4 text still says runs 05–12 are not started. That text is frozen and was not edited. The approval of runs 05–12 is the `approved_by` record of PR #520.
