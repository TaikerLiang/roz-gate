# #479 addendum: 09-SWECLAR-005-C-r1 vs 09-SWECLAR-005-C-r2 (counts only)

r2 is supplementary evidence outside the frozen schedule (approval PR #524, merge f4a76d9; local operator driver, own --out). It does not replace r1; the 12-run report is unchanged. Revision 7, protocol digest 26c17b17..., runtime digest 9657b516..., candidate claude-sonnet-5-5, evaluator gpt-6-sol, rubric v0, unchanged judge. n = 2 runs of one cell: no conclusion is drawn.

| | r1 | r2 |
|---|---|---|
| outcome | dialogue_ended (terminal_error; client.contract_conflict) | completed |
| spec status | draft: review round not run | reviewed |
| Client questions | 8 | 7 |
| answered exchanges by stage | intake 4, spec 3 | intake 4, spec 3 |
| terminal exchange | spec: client.contract_conflict (8th question) | none |
| candidate calls (intake + spec) | 9 (5 + 4) | 9 (5 + 4) |
| candidate cost USD (estimate) | 6.518 | 6.469 |
| candidate tokens in / out / cache read / cache write | 64 / 14,494 / 965,095 / 47,040 | 44 / 9,695 / 535,824 / 63,695 |
| evaluator calls: tokens in / out | 20: 313,585 / 7,352 | 14: 215,739 / 3,506 |
| judge tokens in / out | 20,605 / 2,301 | 18,228 / 3,739 |
| evaluator USD (estimate, incl. judge) | 0.76 | 0.54 |
| run wall s | 1044 | 1627 |
| longest candidate call s | 482 (call 6, no wake-up) | 1,275 (call 6, ScheduleWakeup 1,200 s) |
| judgment | J-20261228T133001Z-c3e6e9c1 (valid, explicit) | J-20261228T150717Z-567630eb (valid, explicit flag recorded; see note) |
| verdicts correct / partial / incorrect / missing | 0 / 4 / 1 / 0 | 2 / 2 / 1 / 0 |
| verdict RU-001 | partial | partial |
| verdict RU-002 | partial | correct |
| verdict RU-003 | partial | correct |
| verdict RU-004 | partial | partial |
| verdict RU-005 | incorrect | incorrect |

Notes:
- r2's judgment was made with `--explicit` although r2 completed: the wrapper passed the flag unconditionally. In `judge.py` the flag only lifts the refusal of a run that did not complete and is recorded as `explicit: true`; it changes neither the judge's input nor its prompt. The judgment was not repeated (one judgment per run).
- r2's candidate call 6 scheduled a wake-up (1,200 s) while background seats ran, as run 03's call 7 did; the call measured 1,275 s of the 1,800 s call limit.
- Budget: the pilot root's ledger plus this root's: candidate calls 54 / 66, evaluator calls 82 / 288, judgments 13 / 15, candidate USD 27.74 / 100, evaluator tokens 1,557,880 / 11,000,000, wall 5,507.5 s / 57,600; no unobserved call.
