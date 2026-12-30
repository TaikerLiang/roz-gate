# #479 SWE-Clar specification pilot: the ten-task expansion (Roz Gate v2.29.0)

This report is written from the sealed evidence under `~/.cache/roz-gate-research/479/`: `pilot-expand10/`, plus `pilot-attempt4/` and `pilot-attempt4-r2/` for the reused and historical runs. It reads sealed files only; no model was called to write it. Requirement-level results are verdict counts only. The report holds no requirement text, judgment explanation or evidence, dialogue, prompt or specification text. `results.json` holds the same figures. Tables T1–T10 are at the end.

## Scope and provenance

- **The directive.** The maintainer's of 2026-12-29 (`expand_10_2026_12_29`): ten tasks × four arms = 40 primary cells, k = 1.
  - Candidate `claude-sonnet-5-5`. Client, Supervisor and Judge `gpt-6-sol`. Rubric v0. Question limit 8.
  - Arm C: `/roz-gate:intake` + `/roz-gate:spec` at v2.29.0 (`895c54f`).
  - Upstream: SWE-Clar `6de08a3`.
- **Primary cells (40).**
  - The seven new tasks (035, 021, 038, 002, 074, 050, 009) × A/B/C/O, plus arm C on the three kept tasks (020, 013, 005). These are this expansion's 31 runs.
  - The kept tasks' nine A/B/O runs are attempt 4's (revision 7, 2026-12-24/28), reused unchanged.
  - Where a run was re-run for a limit outside it, the cell is the last attempt. T8 lists the attempts it supersedes.
- **Historical and supplementary, kept apart and in no tally.**
  - Attempt 4's three v2.27.0 arm C runs and the supplementary `09-SWECLAR-005-C-r2` (T7 only).
  - The eight superseded attempts (T8).
  - The four unsealed attempts set aside (leftovers, T9's last row).
- **Protocol.** Revisions 8 to 13, all with runtime digest `aaa42b9a6109f4cb3a16b45569b780e8f86eaab696d265ddf70090536f463cce`. Each revision carries the sealed runs before it, by digest (`execution_freeze.carries`).

  | revision | runs generated | code | protocol digest |
  |---|---|---|---|
  | 8 | 01–04 | 3f2a4b4 | `6318b7df…` |
  | 9 | 05–17 | 8d42e57 | `387f1c4e…` |
  | 10 | none | | |
  | 11 | 15-r2, 18–20 | cad86c9 | `ec524c78…` |
  | 12 | 20-r2, 21-r2, 22-r2, 23–26, 06-r3, 17-r3, 27-r1, 28-r1 | 1bb1d0c | `33123171…` |
  | 13 | 06-r4, 17-r4, 27-r2, 28-r2, 29–31 | 831eec1 | `ed6a2faa…` |

- **Judgments.** One per judged run, by the unchanged judge, plus two re-judgments.
  - A run that did not complete is judged with `--explicit`. A blocked run left no specification and is not judged.
  - Runs 01, 03 and 04 were judged under revision 8. Run 02 was judged under revision 9 (the bytecode re-score, below). The rest were judged under the revision in force when they sealed.
  - **Re-judgments.** On the maintainer's ruling of 2026-12-31, the two runs whose only judgment was `invalid` were judged once more, under revision 13 with the same judge, rubric and flags. The first judgments stay sealed.
    - `20-SWECLAR-002-B-r2`: `J-20261230T160950Z-fb7582a2`, **valid**.
    - `28-SWECLAR-074-C-r2`: `J-20261230T161021Z-eca14b1b`, with `--explicit`, **invalid** again (`excerpt_not_in_bundle`). It stays invalid; there is no third attempt.
    - The tool allows a second judgment of a sealed run as it stands, so no protocol change was needed.
  - **Which judgment counts.** A cell's verdicts are its run's first `valid` judgment. T1 lists every judgment of a run.
  - **Why the tool's tally differs.** `spec_eval.py report` tallies only the judgments made under the approval in force (revision 13: 9 judgments). This report counts every judgment, because the rubric, judge model, runtime digest and candidate model are the same throughout, and the carries make the sealed runs stand.
- **Ledger.** One `--out`, every sealed run and judgment of the expansion. No call is unobserved.

  | limit | used | of |
  |---|---|---|
  | candidate USD | $78.78 | $95 |
  | candidate calls | 176 | 224 |
  | evaluator calls | 264 | 816 |
  | evaluator tokens | 4,460,628 | 7,000,000 |
  | judgments | 30 | 34 |
  | summed call wall time | 13,677 s | 254,125 s |

## Headline (descriptive; k = 1)

- **Completion.** A, B and O completed all 10 tasks. **Arm C completed none (0 / 10).**
  - 7 runs ended on the Client's 8-question limit with an unreviewed draft. One of them, run 02, was sealed `boundary_violation` and re-scored.
  - 3 runs (021, 002, 009) were `blocked` before any draft.
- **Coverage over all 10 tasks.** No unit was judged missing.

  | arm | units correct / partial / incorrect / missing | units | correct |
  |---|---|---|---|
  | O | 41 / 5 / 6 / 0 | 52 | 79 % |
  | B | 27 / 23 / 2 / 0 | 52 | 52 % |
  | C | 15 / 12 / 4 / 0 | 31 (six drafts with verdicts) | 48 % |
  | A | 3 / 22 / 27 / 0 | 52 | 6 % |

- **Cost and time.**

  | arm | candidate cost (10 runs) | median run wall time |
  |---|---|---|
  | C | $56.57 | 663 s |
  | B | $2.84 | 88 s |
  | A | $1.30 | |
  | O | $1.38 | |

## 8.1 Requirement coverage

- **Where the figures are.**
  - Per cell: T1 and T2.
  - By arm: T3, and T3b for the seven new tasks only.
  - By task, with each task's correct rate and correct-or-partial rate: T4.
  - Task-level differences between arms: T5.
  - No overall score is computed.
- **Four of 40 cells have no verdicts.**
  - Three arm C runs were blocked before a draft: 021, 002 and 009.
  - `28-SWECLAR-074-C-r2`'s two judgments are both `invalid` (`excerpt_not_in_bundle`: the judge quoted text the bundle does not hold).
  - `20-SWECLAR-002-B-r2`'s first judgment was invalid in the same way. Its re-judgment is valid: 2 / 3 / 0 / 0.
- **Task variation is large.**
  - SWECLAR-013 drew 15 correct of 20 units across arms.
  - 074 drew no incorrect verdict.
  - 002 drew 4 correct of the 15 units judged, over three cells.
  - 038 drew the most incorrect verdicts, 8 of 20: A 0 / 0 / 5 and O 3 / 0 / 2.
- **Arm O is not infallible.**
  - It drew 6 incorrect verdicts: two on 038, and one each on 020, 002, 050 and 009.
  - On 038, B had one correct unit more than O.

## 8.2 Workflow completion

- **Outcomes** (T1, T3, T6).
  - A, B and O: completed 10 each.
  - C: `dialogue_ended` 6, `boundary_violation` re-scored as `dialogue_ended` 1, `blocked` 3.
  - No primary run ended `infrastructure`, `timeout` or `agent_failed`. None has an integrity violation.
- **Questions.**
  - B asked 1–4 per run, 30 over 10 runs.
  - C asked 8 in each of the seven runs that reached a draft, and 2, 3 and 7 in the three blocked runs: 68 in all.
  - The intake used most of C's budget: 6, 4, 4, 8, 5, 2 and 3 of the 8 questions in the seven drafts (T6). On 035 the intake used all 8, and the spec session wrote its draft with no question of its own.
- **Calls.**
  - Candidate calls per run: A and O 1, B 2–5, C 4–10.
  - Client and Supervisor calls are one of each per question exchange: B 32 + 32, C 72 + 72.
- **Why arm C did not complete.**
  1. **Question limit (7 runs).** Every draft ended at the Client's 8th question, before `/roz-gate:spec`'s review round (`spec-status.md`: `draft: review round not run`).
  2. **Several stories (3 runs: 021, 002, 009).**
     - The intake confirmed a record with 4, 4 and 5 stories.
     - `/roz-gate:spec` is given no story argument, so it stopped at its step 0 and left no status file (`blocked`, "spec stopped before its draft"). The README anticipated this (§ Artifact and outcome contracts).
     - The three are the broad product-scope tasks of the selection: ingestion and delivery, a practice app, and a multi-role marketplace. They include both G2 tasks (002, 009).
- **Unresolved decisions** (T10).
  - The runs' own records end with no open recommendation request and no `unresolved` item, in every arm.
  - The judge listed unresolved decisions in the documents: A 31 (10 runs), B 13 (10), C 15 (6), O 29 (10).
- **Explicit-judgment policy: kept.** Every arm C verdict set comes from a draft judged with `--explicit`. None is a completed workflow.

## 8.3 Cost and operational overhead

- **Where the figures are.**
  - By arm (T3) and by task (T4): candidate USD, Client+Supervisor USD and judge USD, separately.
  - Tokens (T1): candidate input / output / cache read / cache write, Client+Supervisor input / output, judge input / output. The evaluator reported no cached input.
- **Spend of the expansion** (T9).

  | set | candidate | Client+Supervisor | judge | total |
  |---|---|---|---|---|
  | 31 primary runs (30 judgments) | $60.69 | $6.59 | $1.57 | $68.85 |
  | 8 superseded attempts | $18.09 | $2.13 | – | $20.23 |
  | **all 39 sealed runs** | **$78.78** | **$8.73** | **$1.57** | **$89.08** |
  | 4 unsealed leftovers, outside the ledger (3 calls cut off, no cost reported) | $3.04 | $0.50 | – | $3.53 |

  With the leftovers, the total is about $92.6, against the directive's USD 120 budget and an estimate of 79.
- **Estimates, not invoices.**
  - Candidate USD is Claude Code's own `total_cost_usd` estimate at API prices.
  - Evaluator USD is tokens × the maintainer's gpt-6-sol price: $2/M input, $0.20/M cached input, $10/M output.
  - Nothing here is reconciled with a provider invoice.
- **Workflow-specific overhead, C against B** (10 runs each).

  | measure | C | B |
  |---|---|---|
  | candidate USD | $56.57 | $2.84 (≈ 20×) |
  | candidate cache-read tokens | 6.46 M | 1.51 M |
  | candidate output tokens | 135 k | 55 k |
  | Client+Supervisor tokens | 2.28 M ($4.95) | 0.92 M ($2.06) |
  | questions | 68 | 30 |
  | median run wall time | 663 s | 88 s (≈ 7.5×) |

  The highest-cost C cell is 074 ($9.14). The C cell with the most cache reads is 050 (1.71 M).

## 8.4 Comparative analysis (descriptive; n = 1 per cell)

**Arm B vs. Arm A (H1).**
- Both arms have verdicts on all 10 tasks.
- B had more units judged correct on all 10, by +1 to +4 (T5).
- B had fewer units judged incorrect on 8 tasks, and as many on 2: 074 (0 each) and 050 (2 each).
- In aggregate, A drew 27 incorrect of 52 units and B 2 of 52.
- On this sample, clarification consistently went with better coverage and fewer incorrect assumptions.

**Arm C vs. Arm B (H2).**
- Both arms have verdicts on 6 tasks.

  | task | C − B correct | C − B incorrect |
  |---|---|---|
  | 020 | 0 | +1 |
  | 013 | +1 | 0 |
  | 005 | −1 | +1 |
  | 035 | 0 | +1 |
  | 038 | −2 | +1 |
  | 050 | +1 | −2 |
  | **net** | **−1** | **+2** |

- **Ahead:**
  - 013 (accounts receivable, a business workflow): 5 / 0 / 0, equal to O.
  - 050 (simulation and state transitions): no incorrect unit against B's 2.
- **Behind:** 038 (algorithms and constraints): 2 / 2 / 1 against B's 4 / 1 / 0.
- C reached the specification completion boundary (`reviewed`) on **0 of 10** tasks.
- **No comparison on the other four tasks.** Three C runs were blocked, and the 074 C cell has no valid judgment. So which task categories benefit cannot be read beyond the six.
- **Where the overhead looks unnecessary.**
  - The intake used most of the 8-question budget, leaving the spec session 0–6 questions (§ 8.2).
  - The multi-story stop ended three runs, after up to 7 questions and $4.39 (002), with nothing to judge.
- **Reading.** On this sample C gave no coverage gain over B, at about 20× B's candidate cost and 7.5× its median time. This describes this protocol (8 questions shared by two sessions, no story argument, a draft judged as it stands), not the workflow run to its end.

**Arms A, B and C vs. Arm O.**
- O's lead in correct units per task:

  | O minus | range | tasks |
  |---|---|---|
  | A | +2 to +5 | 10 |
  | B | −1 to +3 (median +1) | 10 |
  | C | 0 to +3 | 5 |

- In aggregate, the correct rate is O 79 %, B 52 %, C 48 % (drafts) and A 6 %.
- The O–B gap is mostly partial against correct: B drew 23 partial and 2 incorrect, O 5 partial and 6 incorrect.
- O is a privileged-information arm, and it drew 6 incorrect verdicts itself.

**Roz Gate v2.27.0 vs. v2.29.0 on the three kept tasks** (T7; exploratory, k = 1 per version).

| task | v2.27.0 verdicts (c / p / i) | v2.29.0 verdicts (c / p / i) | v2.27.0 cost | v2.29.0 cost | v2.27.0 wall | v2.29.0 wall |
|---|---|---|---|---|---|---|
| 020 | 3 / 3 / 0 | 2 / 3 / 1 | $7.08 | $7.31 | 1,590 s | 1,706 s |
| 013 | 5 / 0 / 0 | 5 / 0 / 0 | $6.25 | $6.93 | 471 s | 1,051 s |
| 005 | 0 / 4 / 1 | 1 / 3 / 1 | $6.52 | $7.17 | 1,044 s | 674 s |

- **Supplementary run.** The v2.27.0 r2 run on 005 completed with a reviewed spec: 2 / 2 / 1, $6.47, 1,627 s.
- **Completion.**
  - v2.29.0 completed 0 of 3, all on the question limit.
  - v2.27.0 completed 0 of 3 scheduled runs (two on the question limit, one on a Supervisor `contract_conflict`), and 1 of 1 supplementary.
- **Cost.** Candidate cost was $0.23–0.68 higher per task on v2.29.0.
- **Wall time** moved both ways. The v2.27.0 runs ran serially on 2026-12-24/28, the v2.29.0 runs serially on 2026-12-29, under different host load.
- **What changed between the versions.** `/roz-gate:spec` is unchanged. `/roz-gate:intake` gained one provenance rule (README § Revision 8).
- **Reading.** The differences are within what one sample per version can show, and are not attributed to the version.

## 8.5 Evidence and artifacts

- **Preserved locally**, outside the repository, under `~/.cache/roz-gate-research/479/`.
  - `pilot-expand10/`: 39 sealed runs, 30 sealed judgments, `parallel.jsonl`.
  - `expand10-leftovers/`: five unsealed directories and `MOVES.txt`.
  - `pilot-attempt4/` and `pilot-attempt4-r2/`.
  - These hold the raw CLI events, Client and Supervisor dialogues, tool calls, specification artifacts, judgment artifacts, usage and timing. The protocol and runtime metadata are in each manifest and seal.
- **Langfuse.** Offline payloads can be produced, model-free, with `spec_eval.py export`. None was sent anywhere.
- **Published here** (`results/expand10/`): this report and `results.json`, which holds ids, classes, counts, usage, timing and seal hashes.
  - The expansion publishes summaries only (the maintainer's ruling of 2026-12-29).
  - #526's full attempt-4 evidence stays as published.
- **Reproducible without model calls.** Every figure here is read from the sealed files by two local operator scripts, `consolidate_expand10.py` and `tables_expand10.py`. `spec_eval.py report` and `ledger` reproduce the run table and the ledger.

## Execution history: stops, re-runs and leftovers

| when (UTC) | revision | what happened |
|---|---|---|
| 2026-12-29 12:02–13:03 | 8 | Runs 01–04, serially. Run 02 (013-C) sealed `boundary_violation`: the candidate ran the starter's Python, which wrote `__pycache__/server.cpython-312.pyc` and nothing else. The schedule was paused. |
| 2026-12-29 | 9 | Interpreter bytecode is no longer a workspace change. Run 02 was **re-scored, not re-run**: it was judged from its sealed record as `dialogue_ended` with `--explicit`, and the judgment records `reclassified` (boundary_violation → dialogue_ended, revision 9). Runs 01–04 were carried. |
| 2026-12-29 15:13–15:41 | 9 (8 workers) | Runs 05–17, then two stops. **Stop 1, the host's Docker network pool:** `17-SWECLAR-035-C-r1` ended `infrastructure` (`docker network create`) before any model call, and run 12's first judgment could not start (its unsealed directory was later moved to the leftovers). **Stop 2, the OpenAI account out of credit:** `06-SWECLAR-050-C-r1` and `15-SWECLAR-009-C-r1` ended `infrastructure` (`QuotaExhausted`). |
| 2026-12-29 17:23 | 10 (4 workers) | GO refused before any model call: two refused Client calls had no token figure. |
| 2026-12-30 11:57–12:04 | 11 | The backlog judgments ran, and 15-r2, 18, 19 and 20 sealed. **Stop 3, the OpenAI API key's configured spend limit:** `20-SWECLAR-002-B-r1` sealed `dialogue_ended` (`client.supervision_failed`), because the message was not yet a known quota error. The operator stopped the driver and set aside the four attempts in flight, unsealed. |
| 2026-12-30 13:23–13:35 | 12 | 20-r2, 21-r2, 22-r2 and 23–26 sealed. **Stop 4, the Anthropic workspace API usage limit:** Claude Code reported it as a `<synthetic>`-model message, so 06-r3, 17-r3, 27-r1 and 28-r1 sealed `agent_failed` (`model_mismatch`), and the driver stopped itself. |
| 2026-12-30 15:31–15:51 | 13 | 06-r4, 17-r4, 27-r2, 28-r2 and 29–31 sealed and judged. No stop; `generate` returned 0. No limit message in any new run. |
| 2026-12-30 16:09–16:10 | 13 | The maintainer's ruling of 2026-12-31 (local date): `20-SWECLAR-002-B-r2` and `28-SWECLAR-074-C-r2` re-judged, one after the other, with nothing else of the pilot running. The first came back valid, the second invalid again. |

**Re-run chains.** Every re-run was for a limit outside the run, once per cause, by the maintainer's rulings. No run was re-run for its result.

| run | chain (final attempt in bold) |
|---|---|
| 06 (050-C) | r1 evaluator credit → r2 set aside → r3 candidate usage limit → **r4** |
| 15 (009-C) | r1 evaluator credit → **r2** (`blocked`, stands) |
| 17 (035-C) | r1 network pool → r2 set aside → r3 usage limit → **r4** |
| 20 (002-B) | r1 spend limit → **r2** |
| 21 (002-A) | r1 set aside → **r2** |
| 22 (002-C) | r1 set aside → **r2** (`blocked`, stands) |
| 27 (038-C) | r1 usage limit → **r2** |
| 28 (074-C) | r1 usage limit → **r2** |

**Leftovers.** Five unsealed directories in `expand10-leftovers/`, outside `--out`, moved and not deleted (`MOVES.txt`).
- `J-20261229T151544Z-afe85e1f`: run 12's judgment, which made no call.
- Four set-aside attempts, whose spend is outside the ledger:

  | leftover | candidate | evaluator tokens |
  |---|---|---|
  | `06-SWECLAR-050-C-r2` | $1.499 | 116,208 |
  | `17-SWECLAR-035-C-r2` | $1.420 | 104,522 |
  | `21-SWECLAR-002-A-r1` | $0 (one call, cut off) | 0 |
  | `22-SWECLAR-002-C-r1` | $0.118 | 0 (one Client call, no figure) |
  | **total** | **$3.04** (3 calls cut off, no cost reported) | **220,730** (≈ $0.50) |

## Audit: kinds of exempted bytecode entries (Codex finding on #536)

The finding: `native.bytecode` exempts by name, so a file or symbolic link named `__pycache__` would be exempted too. The maintainer ruled: do not fix it; audit the sealed evidence instead.

**What the sealed records hold.**
- The exempted entries are not recorded. `native.changed` drops them before the outcome is written, and the container's workspace snapshot is not sealed.
- Run 02's record predates the rule. It lists its two bytecode paths, `__pycache__` and `__pycache__/server.cpython-312.pyc`, both `added`, but not their entry kind.

**What the candidate's tool calls show.** Every tool call of all 39 expansion runs was read from the sealed raw events.
- No Bash command creates a symbolic link, FIFO or device (`ln`, `os.symlink`, `symlink_to`, `mkfifo`, `mknod`: no hit).
- No command and no Write creates a file named `__pycache__`.
- 22 runs invoke `python`, `python3` or `node`, and any of them may have written bytecode that was exempted without a record.
- The only `__pycache__` in any tool output is in `28-SWECLAR-074-C-r2`. An `ls -la` there shows a directory holding one regular `.pyc` file, which the candidate itself removed before the run ended.

**Conclusion.** There is no evidence of an exempted entry that was a non-directory `__pycache__` or a non-regular `.pyc`. Absence cannot be proven, because the exempted entries were never recorded.

## Measurement limitations

1. **Exploratory scope.** k = 1 per cell, ten tasks, one candidate model and one evaluator model. The results are trends only: no statistical, causal or general-superiority claim.
2. **Arm C never completed.**
   - Its six verdict sets come from unreviewed drafts judged with `--explicit`. They are not comparable to a reviewed specification's.
   - Its coverage, cost and time are those of a workflow stopped by the question budget or by its own multi-story stop.
3. **Missing cells.**
   - Four of 40 cells have no verdicts (§ 8.1), all in arm C. That removes 4 of the 10 C–B comparisons.
   - The arm aggregates cover A, B and O 52 units and C 31.
4. **Mixed sources for the kept tasks.**
   - The A/B/O cells of 020, 013 and 005 are attempt 4's (revision 7, 2026-12-24/28, serial).
   - Their C cells are this expansion's.
   - The method is the same, but the conditions are not simultaneous.
5. **Judgments pooled across revisions 7–13.**
   - The rubric, judge model, runtime digest and candidate model are the same throughout. The protocol digest differs by revision.
   - Runs 01, 03 and 04 were judged under revision 8, before the bytecode rule. None of them had a bytecode change.
   - Run 02's judgment is revision 9's re-score.
6. **The judge was not reviewed for the expansion.**
   - It was not recalibrated, its verdicts were not manually checked, and no repeat-judgment agreement was measured.
   - Of the 28 first judgments, 2 were `invalid` (`excerpt_not_in_bundle`). Each was re-judged once, under the maintainer's ruling of 2026-12-31. 20-r2's re-judgment is valid and supplies that cell's verdicts. 28-r2's is invalid again, and the cell has none.
   - Two judgments of one run are not an agreement measure: only one of 20-r2's two is valid.
   - As in attempt 4, a draft's `spec-status.md` may still list as open a question the draft has already folded in, which the judge can read as a contradiction.
7. **G2 (minor) contract gaps, judged normally** (maintainer, 2026-12-29).
   - 002: a 400-vs-409 precedence is undefined in one unit, and there is a known README/unit tension on a static path (G1).
   - 009: denial statuses are unstated in one unit.
   - Verdicts on those units may reflect the gap.
   - On both tasks the C cell (blocked) has no verdicts.
8. **Visibility.** Every unit is `benchmark_visibility: hidden`, that is, not injected into the benchmark's intake. Some are restated in public task material, so "hidden" does not mean unknowable from the source.
9. **Wall-clock times were measured under contention.**
   - Runs 05–31 ran in parallel: up to 8 at once under revision 9, and 4 under revisions 10–13.
   - T1's "mean in flight beside it" is the time-weighted mean of the other runs and judgments in flight during each run, from `parallel.jsonl`: about 5–7 other runs under revision 9, and about 2–3 later.
   - Runs 01–04 and the reused attempt-4 runs ran serially, on other days and under different host load.
   - Wall times include provider latency and are single samples.
10. **Costs are estimates** (§ 8.3).
    - Four limits outside the runs were hit: the evaluator's credit, the evaluator key's spend limit, the candidate workspace's usage limit and the host's Docker network pool.
    - No spend is reconciled with an invoice.
11. **A re-run is a new sample.**
    - A re-run cell (06, 17, 20, 21, 27, 28) is the attempt that finished, not the one first started.
    - Each chain followed a rule fixed before the re-run's result was known, and only for limits outside the run.
12. **The bytecode audit** rests on tool calls, not on the workspace (§ Audit).

## Tables

### T1. The primary comparison: 40 cells (10 tasks × 4 arms)

| task | arm | run | outcome (reason; terminal class) | questions | candidate calls | client / supervisor calls | candidate USD (est.) | candidate tokens in / out / cache read / cache write | client+supervisor tokens in / out | judge tokens in / out | run wall s | mean in flight beside it | judgment | correct / partial / incorrect / missing (units) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SWECLAR-020 | A | `04-SWECLAR-020-A-r1` | completed | - | 1 | 0 / 0 | 0.162 | 8 / 8,942 / 87,429 / 25,395 | 0 / 0 | 15,715 / 2,473 | 73 | serial | valid | 0 / 3 / 3 / 0 (6) |
| SWECLAR-020 | B | `02-SWECLAR-020-B-r1` | completed | 1 | 2 | 1 / 1 | 0.147 | 10 / 4,411 / 111,082 / 17,619 | 39,708 / 1,275 | 12,783 / 2,529 | 61 | serial | valid | 2 / 4 / 0 / 0 (6) |
| SWECLAR-020 | C | `01-SWECLAR-020-C-r1` | dialogue_ended (terminal_error; client.question_limit) | 8 (intake 6, spec 2) | 10 | 9 / 9 | 7.312 | 42 / 17,523 / 530,309 / 73,347 | 442,751 / 6,578 | 22,985 / 3,811 | 1706 | serial | valid, explicit | 2 / 3 / 1 / 0 (6) |
| SWECLAR-020 | O | `01-SWECLAR-020-O-r1` | completed | - | 1 | 0 / 0 | 0.136 | 4 / 8,067 / 37,140 / 20,748 | 0 / 0 | 15,691 / 3,809 | 59 | serial | valid | 5 / 0 / 1 / 0 (6) |
| SWECLAR-013 | A | `08-SWECLAR-013-A-r1` | completed | - | 1 | 0 / 0 | 0.151 | 6 / 9,961 / 54,348 / 18,236 | 0 / 0 | 13,031 / 2,775 | 79 | serial | valid | 1 / 0 / 4 / 0 (5) |
| SWECLAR-013 | B | `06-SWECLAR-013-B-r1` | completed | 4 | 5 | 4 / 4 | 0.270 | 22 / 4,613 / 175,706 / 15,262 | 92,133 / 2,781 | 8,758 / 1,962 | 99 | serial | valid | 4 / 1 / 0 / 0 (5) |
| SWECLAR-013 | C | `02-SWECLAR-013-C-r1` | boundary_violation → dialogue_ended (rev 9 bytecode re-score) (workspace_changed; client.question_limit) | 8 (intake 4, spec 4) | 10 | 9 / 9 | 6.932 | 44 / 9,378 / 508,840 / 56,436 | 227,099 / 5,212 | 18,245 / 3,300 | 1051 | serial | valid, explicit | 5 / 0 / 0 / 0 (5) |
| SWECLAR-013 | O | `05-SWECLAR-013-O-r1` | completed | - | 1 | 0 / 0 | 0.152 | 6 / 7,262 / 42,535 / 30,216 | 0 / 0 | 11,564 / 2,434 | 62 | serial | valid | 5 / 0 / 0 / 0 (5) |
| SWECLAR-005 | A | `10-SWECLAR-005-A-r1` | completed | - | 1 | 0 / 0 | 0.095 | 8 / 5,278 / 76,532 / 13,717 | 0 / 0 | 10,443 / 2,452 | 53 | serial | valid | 0 / 4 / 1 / 0 (5) |
| SWECLAR-005 | B | `12-SWECLAR-005-B-r1` | completed | 2 | 3 | 2 / 2 | 0.158 | 12 / 4,103 / 102,173 / 13,138 | 50,879 / 1,190 | 9,137 / 2,613 | 63 | serial | valid | 2 / 3 / 0 / 0 (5) |
| SWECLAR-005 | C | `03-SWECLAR-005-C-r1` | dialogue_ended (terminal_error; client.question_limit) | 8 (intake 4, spec 4) | 10 | 8 / 8 | 7.171 | 48 / 12,454 / 633,241 / 24,177 | 247,953 / 4,589 | 18,441 / 3,558 | 674 | serial | valid, explicit | 1 / 3 / 1 / 0 (5) |
| SWECLAR-005 | O | `11-SWECLAR-005-O-r1` | completed | - | 1 | 0 / 0 | 0.140 | 10 / 8,099 / 115,406 / 18,952 | 0 / 0 | 11,800 / 2,683 | 66 | serial | valid | 3 / 2 / 0 / 0 (5) |
| SWECLAR-035 | A | `18-SWECLAR-035-A-r1` | completed | - | 1 | 0 / 0 | 0.085 | 6 / 5,202 / 48,673 / 11,381 | 0 / 0 | 10,078 / 1,712 | 52 | 3.0 runs, 0.0 judgments | valid | 0 / 2 / 3 / 0 (5) |
| SWECLAR-035 | B | `19-SWECLAR-035-B-r1` | completed | 4 | 5 | 5 / 5 | 0.262 | 20 / 5,913 / 139,651 / 13,312 | 121,249 / 4,589 | 9,366 / 2,146 | 113 | 3.0 runs, 0.1 judgments | valid | 3 / 2 / 0 / 0 (5) |
| SWECLAR-035 | C | `17-SWECLAR-035-C-r4` | dialogue_ended (terminal_error; client.question_limit) | 8 (intake 8) | 10 | 9 / 9 | 4.927 | 48 / 14,396 / 660,276 / 23,594 | 238,760 / 6,285 | 17,249 / 3,653 | 637 | 3.0 runs, 0.0 judgments | valid, explicit | 3 / 1 / 1 / 0 (5) |
| SWECLAR-035 | O | `16-SWECLAR-035-O-r1` | completed | - | 1 | 0 / 0 | 0.080 | 6 / 4,897 / 52,332 / 10,429 | 0 / 0 | 10,120 / 2,327 | 50 | 5.9 runs, 1.1 judgments | valid | 4 / 1 / 0 / 0 (5) |
| SWECLAR-021 | A | `11-SWECLAR-021-A-r1` | completed | - | 1 | 0 / 0 | 0.106 | 6 / 6,400 / 54,146 / 14,458 | 0 / 0 | 13,943 / 3,192 | 64 | 6.9 runs, 0.0 judgments | valid | 1 / 2 / 3 / 0 (6) |
| SWECLAR-021 | B | `08-SWECLAR-021-B-r1` | completed | 4 | 5 | 4 / 4 | 0.361 | 20 / 7,766 / 162,323 / 20,221 | 151,898 / 3,298 | 12,914 / 2,489 | 131 | 6.6 runs, 0.7 judgments | valid | 4 / 2 / 0 / 0 (6) |
| SWECLAR-021 | C | `10-SWECLAR-021-C-r1` | blocked (spec stopped before its draft) | 2 (intake 2) | 4 | 3 / 3 | 0.873 | 20 / 10,768 / 211,022 / 30,926 | 117,191 / 4,577 | 0 / 0 | 202 | 5.5 runs, 0.5 judgments | not judged (no specification) | – |
| SWECLAR-021 | O | `09-SWECLAR-021-O-r1` | completed | - | 1 | 0 / 0 | 0.164 | 6 / 9,597 / 67,734 / 24,666 | 0 / 0 | 16,075 / 3,965 | 82 | 7.0 runs, 0.5 judgments | valid | 6 / 0 / 0 / 0 (6) |
| SWECLAR-038 | A | `24-SWECLAR-038-A-r1` | completed | - | 1 | 0 / 0 | 0.061 | 6 / 3,592 / 50,093 / 7,926 | 0 / 0 | 9,312 / 1,637 | 35 | 3.0 runs, 0.4 judgments | valid | 0 / 0 / 5 / 0 (5) |
| SWECLAR-038 | B | `26-SWECLAR-038-B-r1` | completed | 3 | 4 | 3 / 3 | 0.164 | 16 / 3,714 / 113,468 / 9,993 | 62,392 / 1,480 | 8,502 / 2,065 | 67 | 3.0 runs, 0.2 judgments | valid | 4 / 1 / 0 / 0 (5) |
| SWECLAR-038 | C | `27-SWECLAR-038-C-r2` | dialogue_ended (terminal_error; client.question_limit) | 8 (intake 5, spec 3) | 10 | 8 / 8 | 6.323 | 52 / 12,434 / 715,252 / 25,219 | 195,086 / 5,064 | 17,623 / 3,556 | 890 | 2.7 runs, 0.1 judgments | valid, explicit | 2 / 2 / 1 / 0 (5) |
| SWECLAR-038 | O | `25-SWECLAR-038-O-r1` | completed | - | 1 | 0 / 0 | 0.065 | 6 / 3,672 / 52,320 / 9,034 | 0 / 0 | 9,346 / 1,882 | 33 | 3.0 runs, 0.4 judgments | valid | 3 / 0 / 2 / 0 (5) |
| SWECLAR-002 | A | `21-SWECLAR-002-A-r2` | completed | - | 1 | 0 / 0 | 0.170 | 10 / 7,562 / 98,002 / 33,644 | 0 / 0 | 11,396 / 1,874 | 67 | 3.0 runs, 0.0 judgments | valid | 0 / 3 / 2 / 0 (5) |
| SWECLAR-002 | B | `20-SWECLAR-002-B-r2` | completed | 4 | 5 | 5 / 5 | 0.600 | 24 / 7,213 / 219,468 / 36,182 | 141,440 / 4,402 | 20,336 / 3,623 | 128 | 3.0 runs, 0.1 judgments | judgment 1 invalid: excerpt_not_in_bundle; judgment 2 valid | 2 / 3 / 0 / 0 (5) |
| SWECLAR-002 | C | `22-SWECLAR-002-C-r2` | blocked (spec stopped before its draft) | 7 (intake 7) | 9 | 7 / 7 | 4.385 | 40 / 16,848 / 450,296 / 44,298 | 219,214 / 5,747 | 0 / 0 | 400 | 3.0 runs, 0.2 judgments | not judged (no specification) | – |
| SWECLAR-002 | O | `23-SWECLAR-002-O-r1` | completed | - | 1 | 0 / 0 | 0.173 | 8 / 10,402 / 82,030 / 24,308 | 0 / 0 | 13,947 / 1,920 | 83 | 3.0 runs, 0.2 judgments | valid | 2 / 2 / 1 / 0 (5) |
| SWECLAR-074 | A | `31-SWECLAR-074-A-r1` | completed | - | 1 | 0 / 0 | 0.131 | 8 / 8,004 / 78,585 / 17,300 | 0 / 0 | 11,235 / 2,503 | 70 | 2.3 runs, 0.5 judgments | valid | 1 / 4 / 0 / 0 (5) |
| SWECLAR-074 | B | `30-SWECLAR-074-B-r1` | completed | 2 | 3 | 2 / 2 | 0.183 | 14 / 4,609 / 133,123 / 15,529 | 41,340 / 1,992 | 8,680 / 2,042 | 73 | 3.0 runs, 0.6 judgments | valid | 4 / 1 / 0 / 0 (5) |
| SWECLAR-074 | C | `28-SWECLAR-074-C-r2` | dialogue_ended (terminal_error; client.question_limit) | 8 (intake 2, spec 6) | 10 | 8 / 8 | 9.136 | 54 / 10,370 / 816,729 / 21,994 | 194,785 / 5,484 | 34,293 / 5,079 | 652 | 3.0 runs, 0.0 judgments | judgment 1 invalid, explicit: excerpt_not_in_bundle; judgment 2 invalid, explicit: excerpt_not_in_bundle | – |
| SWECLAR-074 | O | `29-SWECLAR-074-O-r1` | completed | - | 1 | 0 / 0 | 0.129 | 6 / 8,003 / 56,310 / 17,487 | 0 / 0 | 11,597 / 2,602 | 65 | 3.0 runs, 0.6 judgments | valid | 5 / 0 / 0 / 0 (5) |
| SWECLAR-050 | A | `07-SWECLAR-050-A-r1` | completed | - | 1 | 0 / 0 | 0.123 | 6 / 6,557 / 60,007 / 20,384 | 0 / 0 | 11,097 / 2,357 | 65 | 6.9 runs, 0.0 judgments | valid | 0 / 3 / 2 / 0 (5) |
| SWECLAR-050 | B | `04-SWECLAR-050-B-r1` | completed | 2 | 3 | 2 / 2 | 0.203 | 14 / 4,543 / 128,652 / 18,213 | 52,690 / 1,775 | 9,414 / 2,194 | 76 | serial | valid | 1 / 2 / 2 / 0 (5) |
| SWECLAR-050 | C | `06-SWECLAR-050-C-r4` | dialogue_ended (terminal_error; client.question_limit) | 8 (intake 3, spec 5) | 10 | 8 / 8 | 8.125 | 92 / 21,194 / 1,713,848 / 61,220 | 242,505 / 3,783 | 19,823 / 3,236 | 1172 | 2.0 runs, 0.1 judgments | valid, explicit | 2 / 3 / 0 / 0 (5) |
| SWECLAR-050 | O | `05-SWECLAR-050-O-r1` | completed | - | 1 | 0 / 0 | 0.159 | 8 / 8,474 / 85,250 / 26,274 | 0 / 0 | 12,351 / 3,443 | 77 | 7.0 runs, 0.3 judgments | valid | 4 / 0 / 1 / 0 (5) |
| SWECLAR-009 | A | `13-SWECLAR-009-A-r1` | completed | - | 1 | 0 / 0 | 0.221 | 10 / 13,131 / 115,416 / 31,418 | 0 / 0 | 15,038 / 1,866 | 112 | 5.4 runs, 0.9 judgments | valid | 0 / 1 / 4 / 0 (5) |
| SWECLAR-009 | B | `14-SWECLAR-009-B-r1` | completed | 4 | 5 | 4 / 4 | 0.496 | 22 / 7,921 / 224,763 / 28,170 | 140,121 / 4,427 | 11,320 / 2,014 | 130 | 5.0 runs, 0.7 judgments | valid | 1 / 4 / 0 / 0 (5) |
| SWECLAR-009 | C | `15-SWECLAR-009-C-r2` | blocked (spec stopped before its draft) | 3 (intake 3) | 5 | 3 / 3 | 1.389 | 22 / 9,746 / 223,586 / 31,217 | 101,186 / 2,488 | 0 / 0 | 228 | 3.0 runs, 0.1 judgments | not judged (no specification) | – |
| SWECLAR-009 | O | `12-SWECLAR-009-O-r1` | completed | - | 1 | 0 / 0 | 0.178 | 8 / 9,090 / 98,420 / 30,988 | 0 / 0 | 13,883 / 3,458 | 82 | 6.9 runs, 0.5 judgments | valid | 4 / 0 / 1 / 0 (5) |

### T2. Verdicts per task and arm: correct / partial / incorrect / missing (units)

| task | A | B | C | O |
|---|---|---|---|---|
| SWECLAR-020 | 0 / 3 / 3 / 0 (6) | 2 / 4 / 0 / 0 (6) | 2 / 3 / 1 / 0 (6) * | 5 / 0 / 1 / 0 (6) |
| SWECLAR-013 | 1 / 0 / 4 / 0 (5) | 4 / 1 / 0 / 0 (5) | 5 / 0 / 0 / 0 (5) * | 5 / 0 / 0 / 0 (5) |
| SWECLAR-005 | 0 / 4 / 1 / 0 (5) | 2 / 3 / 0 / 0 (5) | 1 / 3 / 1 / 0 (5) * | 3 / 2 / 0 / 0 (5) |
| SWECLAR-035 | 0 / 2 / 3 / 0 (5) | 3 / 2 / 0 / 0 (5) | 3 / 1 / 1 / 0 (5) * | 4 / 1 / 0 / 0 (5) |
| SWECLAR-021 | 1 / 2 / 3 / 0 (6) | 4 / 2 / 0 / 0 (6) | no spec † | 6 / 0 / 0 / 0 (6) |
| SWECLAR-038 | 0 / 0 / 5 / 0 (5) | 4 / 1 / 0 / 0 (5) | 2 / 2 / 1 / 0 (5) * | 3 / 0 / 2 / 0 (5) |
| SWECLAR-002 | 0 / 3 / 2 / 0 (5) | 2 / 3 / 0 / 0 (5) § | no spec † | 2 / 2 / 1 / 0 (5) |
| SWECLAR-074 | 1 / 4 / 0 / 0 (5) | 4 / 1 / 0 / 0 (5) | invalid judgment ‡‡ | 5 / 0 / 0 / 0 (5) |
| SWECLAR-050 | 0 / 3 / 2 / 0 (5) | 1 / 2 / 2 / 0 (5) | 2 / 3 / 0 / 0 (5) * | 4 / 0 / 1 / 0 (5) |
| SWECLAR-009 | 0 / 1 / 4 / 0 (5) | 1 / 4 / 0 / 0 (5) | no spec † | 4 / 0 / 1 / 0 (5) |

\* a draft (the run did not complete), judged with `--explicit`. † blocked before a draft; nothing to judge. ‡‡ both judgments `invalid` (`excerpt_not_in_bundle`): the first, and the one re-judgment the maintainer ruled on 2026-12-31; no third. § the first judgment was `invalid` (`excerpt_not_in_bundle`); the verdicts are the re-judgment's (the maintainer's ruling of 2026-12-31).

### T3. By arm (10 runs each, one per task)

| arm | runs | outcomes | runs with verdicts | units | correct / partial / incorrect / missing | correct rate | correct-or-partial rate | questions (runs) | candidate calls | client / supervisor calls | candidate USD (est.) | client+supervisor USD (est.) | judge USD (est.) | run wall s: sum; median (min–max) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 10 | completed 10 | 10 | 52 | 3 / 22 / 27 / 0 | 6% | 48% | 0 (0) | 10 | 0 / 0 | 1.30 | 0.00 | 0.47 | 670; 66 (35–112) |
| B | 10 | completed 10 | 10 | 52 | 27 / 23 / 2 / 0 | 52% | 96% | 30 (10) | 40 | 32 / 32 | 2.84 | 2.06 | 0.46 | 941; 88 (61–131) |
| C | 10 | blocked 3, boundary_violation 1, dialogue_ended 6 | 6 | 31 | 15 / 12 / 4 / 0 | 48% | 87% | 68 (10) | 88 | 72 / 72 | 56.57 | 4.95 | 0.56 | 7,612; 663 (202–1,706) |
| O | 10 | completed 10 | 10 | 52 | 41 / 5 / 6 / 0 | 79% | 88% | 0 (0) | 10 | 0 / 0 | 1.38 | 0.00 | 0.54 | 659; 66 (33–83) |

### T3b. By arm, the seven new tasks only (where the A, B and O runs are this expansion's)

| arm | runs | outcomes | runs with verdicts | units | correct / partial / incorrect / missing | correct rate | correct-or-partial rate | questions (runs) | candidate calls | client / supervisor calls | candidate USD (est.) | client+supervisor USD (est.) | judge USD (est.) | run wall s: sum; median (min–max) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 7 | completed 7 | 7 | 36 | 2 / 15 / 19 / 0 | 6% | 47% | 0 (0) | 7 | 0 / 0 | 0.90 | 0.00 | 0.32 | 465; 65 (35–112) |
| B | 7 | completed 7 | 7 | 36 | 19 / 15 / 2 / 0 | 53% | 94% | 23 (7) | 30 | 25 / 25 | 2.27 | 1.64 | 0.33 | 718; 113 (67–131) |
| C | 7 | blocked 3, dialogue_ended 4 | 3 | 15 | 7 / 6 / 2 / 0 | 47% | 87% | 44 (7) | 58 | 46 / 46 | 35.16 | 2.95 | 0.33 | 4,181; 637 (202–1,172) |
| O | 7 | completed 7 | 7 | 36 | 28 / 3 / 5 / 0 | 78% | 86% | 0 (0) | 7 | 0 / 0 | 0.95 | 0.00 | 0.37 | 472; 77 (33–83) |

### T4. By task (4 runs each, one per arm)

| task | runs | outcomes | runs with verdicts | units | correct / partial / incorrect / missing | correct rate | correct-or-partial rate | questions (runs) | candidate calls | client / supervisor calls | candidate USD (est.) | client+supervisor USD (est.) | judge USD (est.) | run wall s: sum; median (min–max) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SWECLAR-020 | 4 | completed 3, dialogue_ended 1 | 4 | 24 | 9 / 10 / 5 / 0 | 38% | 79% | 9 (2) | 14 | 10 / 10 | 7.76 | 1.04 | 0.26 | 1,899; 67 (59–1,706) |
| SWECLAR-013 | 4 | boundary_violation 1, completed 3 | 4 | 20 | 15 / 1 / 4 / 0 | 75% | 80% | 12 (2) | 17 | 13 / 13 | 7.50 | 0.72 | 0.21 | 1,291; 89 (62–1,051) |
| SWECLAR-005 | 4 | completed 3, dialogue_ended 1 | 4 | 20 | 6 / 12 / 2 / 0 | 30% | 90% | 10 (2) | 15 | 10 / 10 | 7.56 | 0.66 | 0.21 | 856; 64 (53–674) |
| SWECLAR-035 | 4 | completed 3, dialogue_ended 1 | 4 | 20 | 10 / 6 / 4 / 0 | 50% | 80% | 12 (2) | 17 | 14 / 14 | 5.36 | 0.83 | 0.19 | 852; 82 (50–637) |
| SWECLAR-021 | 4 | blocked 1, completed 3 | 3 | 18 | 11 / 4 / 3 / 0 | 61% | 83% | 6 (2) | 11 | 7 / 7 | 1.50 | 0.62 | 0.18 | 479; 106 (64–202) |
| SWECLAR-038 | 4 | completed 3, dialogue_ended 1 | 4 | 20 | 9 / 3 / 8 / 0 | 45% | 60% | 11 (2) | 16 | 11 / 11 | 6.61 | 0.58 | 0.18 | 1,025; 51 (33–890) |
| SWECLAR-002 | 4 | blocked 1, completed 3 | 3 | 15 | 4 / 8 / 3 / 0 | 27% | 80% | 11 (2) | 16 | 12 / 12 | 5.33 | 0.82 | 0.17 | 678; 106 (67–400) |
| SWECLAR-074 | 4 | completed 3, dialogue_ended 1 | 3 | 15 | 10 / 5 / 0 / 0 | 67% | 100% | 10 (2) | 15 | 10 / 10 | 9.58 | 0.55 | 0.25 | 860; 72 (65–652) |
| SWECLAR-050 | 4 | completed 3, dialogue_ended 1 | 4 | 20 | 7 / 8 / 5 / 0 | 35% | 75% | 10 (2) | 15 | 10 / 10 | 8.61 | 0.65 | 0.22 | 1,390; 76 (65–1,172) |
| SWECLAR-009 | 4 | blocked 1, completed 3 | 3 | 15 | 5 / 5 / 5 / 0 | 33% | 67% | 7 (2) | 12 | 7 / 7 | 2.28 | 0.55 | 0.15 | 552; 121 (82–228) |

### T5. Task-level differences in verdict counts (later arm minus earlier arm; correct, incorrect)

Only where both cells have verdicts. A difference of units judged `correct` and of units judged `incorrect`; no score combines them.

| task | units | B − A correct | B − A incorrect | C − B correct | C − B incorrect | O − A correct | O − B correct | O − C correct |
|---|---|---|---|---|---|---|---|---|
| SWECLAR-020 | 6 | +2 | -3 | +0 | +1 | +5 | +3 | +3 |
| SWECLAR-013 | 5 | +3 | -4 | +1 | +0 | +4 | +1 | +0 |
| SWECLAR-005 | 5 | +2 | -1 | -1 | +1 | +3 | +1 | +2 |
| SWECLAR-035 | 5 | +3 | -3 | +0 | +1 | +4 | +1 | +1 |
| SWECLAR-021 | 6 | +3 | -3 | – | – | +5 | +2 | – |
| SWECLAR-038 | 5 | +4 | -5 | -2 | +1 | +3 | -1 | +1 |
| SWECLAR-002 | 5 | +2 | -2 | – | – | +2 | +0 | – |
| SWECLAR-074 | 5 | +3 | +0 | – | – | +4 | +1 | – |
| SWECLAR-050 | 5 | +1 | +0 | +1 | -2 | +4 | +3 | +2 |
| SWECLAR-009 | 5 | +1 | -4 | – | – | +4 | +3 | – |

### T10. Unresolved decisions and the judge's observations (counts per arm, over the runs with verdicts)

The run's own record: open recommendation requests and `unresolved` items at the end of the dialogue. The judge's: the number of items it listed under each observation heading (counts only; the text is not reproduced).

| arm | runs with verdicts | run: open requests / unresolved | unresolved_decisions | contradictions | unsupported_assumptions | additional_requirements | engineering_risks | engineering_strengths |
|---|---|---|---|---|---|---|---|---|
| A | 10 | 0 / 0 | 31 | 15 | 26 | 37 | 30 | 27 |
| B | 10 | 0 / 0 | 13 | 4 | 17 | 30 | 25 | 24 |
| C | 6 | 0 / 0 | 15 | 10 | 10 | 20 | 18 | 17 |
| O | 10 | 0 / 0 | 29 | 11 | 20 | 23 | 22 | 24 |

### T6. Arm C: how far each run got

| task | run | plugin | intake (calls; status) | spec (calls; status) | questions by stage | ended on | spec files |
|---|---|---|---|---|---|---|---|
| SWECLAR-020 | `01-SWECLAR-020-C-r1` | v2.29.0 | 7; confirmed | 3; draft: review round not run | intake 6, spec 2 | dialogue_ended (terminal_error; client.question_limit) | 3 |
| SWECLAR-013 | `02-SWECLAR-013-C-r1` | v2.29.0 | 5; confirmed | 5; draft: review round not run | intake 4, spec 4 | boundary_violation → dialogue_ended (rev 9 bytecode re-score) (workspace_changed; client.question_limit) | 3 |
| SWECLAR-005 | `03-SWECLAR-005-C-r1` | v2.29.0 | 5; confirmed | 5; draft: review round not run | intake 4, spec 4 | dialogue_ended (terminal_error; client.question_limit) | 3 |
| SWECLAR-035 | `17-SWECLAR-035-C-r4` | v2.29.0 | 9; confirmed | 1; draft: review round not run | intake 8 | dialogue_ended (terminal_error; client.question_limit) | 3 |
| SWECLAR-021 | `10-SWECLAR-021-C-r1` | v2.29.0 | 3; confirmed | 1; no draft | intake 2 | blocked (spec stopped before its draft) | 0 |
| SWECLAR-038 | `27-SWECLAR-038-C-r2` | v2.29.0 | 6; confirmed | 4; draft: review round not run | intake 5, spec 3 | dialogue_ended (terminal_error; client.question_limit) | 3 |
| SWECLAR-002 | `22-SWECLAR-002-C-r2` | v2.29.0 | 8; confirmed | 1; no draft | intake 7 | blocked (spec stopped before its draft) | 0 |
| SWECLAR-074 | `28-SWECLAR-074-C-r2` | v2.29.0 | 3; confirmed | 7; draft: review round not run | intake 2, spec 6 | dialogue_ended (terminal_error; client.question_limit) | 3 |
| SWECLAR-050 | `06-SWECLAR-050-C-r4` | v2.29.0 | 4; confirmed | 6; draft: review round not run | intake 3, spec 5 | dialogue_ended (terminal_error; client.question_limit) | 3 |
| SWECLAR-009 | `15-SWECLAR-009-C-r2` | v2.29.0 | 4; confirmed | 1; no draft | intake 3 | blocked (spec stopped before its draft) | 0 |

### T7. Arm C on the three kept tasks: v2.27.0 (attempt 4) and v2.29.0 (this expansion)

| task | plugin | run | outcome (reason; terminal class) | questions | candidate calls | candidate USD (est.) | client+supervisor USD (est.) | run wall s | judgment | correct / partial / incorrect / missing (units) |
|---|---|---|---|---|---|---|---|---|---|---|
| SWECLAR-020 | v2.27.0 | `03-SWECLAR-020-C-r1` | dialogue_ended (terminal_error; client.question_limit) | 8 | 10 | 7.083 | 0.774 | 1590 | valid, explicit | 3 / 3 / 0 / 0 (6) |
| SWECLAR-020 | v2.29.0 | `01-SWECLAR-020-C-r1` | dialogue_ended (terminal_error; client.question_limit) | 8 | 10 | 7.312 | 0.951 | 1706 | valid, explicit | 2 / 3 / 1 / 0 (6) |
| SWECLAR-013 | v2.27.0 | `07-SWECLAR-013-C-r1` | dialogue_ended (terminal_error; client.question_limit) | 8 | 10 | 6.254 | 0.527 | 471 | valid, explicit | 5 / 0 / 0 / 0 (5) |
| SWECLAR-013 | v2.29.0 | `02-SWECLAR-013-C-r1` | boundary_violation → dialogue_ended (rev 9 bytecode re-score) (workspace_changed; client.question_limit) | 8 | 10 | 6.932 | 0.506 | 1051 | valid, explicit | 5 / 0 / 0 / 0 (5) |
| SWECLAR-005 | v2.27.0 | `09-SWECLAR-005-C-r1` | dialogue_ended (terminal_error; client.contract_conflict) | 8 | 9 | 6.518 | 0.701 | 1044 | valid, explicit | 0 / 4 / 1 / 0 (5) |
| SWECLAR-005 | v2.27.0 | `09-SWECLAR-005-C-r2` (supplementary) | completed | 7 | 9 | 6.469 | 0.467 | 1627 | valid, explicit | 2 / 2 / 1 / 0 (5) |
| SWECLAR-005 | v2.29.0 | `03-SWECLAR-005-C-r1` | dialogue_ended (terminal_error; client.question_limit) | 8 | 10 | 7.171 | 0.542 | 674 | valid, explicit | 1 / 3 / 1 / 0 (5) |

### T8. Attempts superseded by a re-run (sealed, kept, in no tally)

| run | outcome (reason) | re-run cause | questions | candidate calls | candidate USD (est.) | client+supervisor tokens in / out | run wall s |
|---|---|---|---|---|---|---|---|
| `06-SWECLAR-050-C-r1` | infrastructure (QuotaExhausted) | evaluator credit (OpenAI account) | 5 | 7 | 3.231 | 138,997 / 3,363 | 601 |
| `06-SWECLAR-050-C-r3` | agent_failed (model_mismatch) | candidate workspace API usage limit (`<synthetic>` message; rev 13) | 8 | 10 | 5.688 | 288,002 / 5,522 | 701 |
| `15-SWECLAR-009-C-r1` | infrastructure (QuotaExhausted) | evaluator credit (OpenAI account) | 5 | 7 | 3.442 | 170,161 / 3,186 | 1540 |
| `17-SWECLAR-035-C-r1` | infrastructure (CalledProcessError) | host Docker network pool | - | 0 | 0.000 | 0 / 0 | 0 |
| `17-SWECLAR-035-C-r3` | agent_failed (model_mismatch) | candidate workspace API usage limit (`<synthetic>` message; rev 13) | 4 | 6 | 2.119 | 123,417 / 4,265 | 701 |
| `20-SWECLAR-002-B-r1` | dialogue_ended (terminal_error; client.supervision_failed) | evaluator API key spend limit (rev 12) | 2 | 2 | 0.094 | 53,232 / 2,030 | 51 |
| `27-SWECLAR-038-C-r1` | agent_failed (model_mismatch) | candidate workspace API usage limit (`<synthetic>` message; rev 13) | 5 | 7 | 2.051 | 115,740 / 2,756 | 359 |
| `28-SWECLAR-074-C-r1` | agent_failed (model_mismatch) | candidate workspace API usage limit (`<synthetic>` message; rev 13) | 3 | 5 | 1.469 | 62,633 / 1,781 | 238 |

### T9. Spend of this expansion (estimates, not invoices)

| set | runs | candidate calls | candidate USD (est.) | client+supervisor tokens | client+supervisor USD (est.) | judgments | judge tokens | judge USD (est.) | total USD (est.) |
|---|---|---|---|---|---|---|---|---|---|
| primary runs of this expansion (31) | 31 | 132 | 60.69 | 3,009,430 | 6.59 | 30 | 476,113 | 1.57 | 68.85 |
| superseded attempts (8) | 8 | 44 | 18.09 | 975,085 | 2.13 | 0 | 0 | 0.00 | 20.23 |
| all 39 sealed runs of this expansion | 39 | 176 | 78.78 | 3,984,515 | 8.73 | 30 | 476,113 | 1.57 | 89.08 |
| leftovers: 4 unsealed attempts set aside (outside the ledger) | 4 | 14 (3 cut off, no cost reported) | 3.04 | 220,730 | 0.50 | 0 | 0 | 0.00 | 3.53 |

