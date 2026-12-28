# SWE-Clar specification pilot: report

Read from 1 sealed run(s) and 1 judgment(s). Protocol: {'protocol_revision': 7, 'protocol_digest': '26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23', 'runtime_digest': '9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c'}.

## Runs

| run | task | arm | outcome | reason | calls | files | questions | decisions | open | unresolved | integrity |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 09-SWECLAR-005-C-r2 | SWECLAR-005 | C | completed |  | 9 | 3 | 7 | client_answer 7 | 0 | 0 | 0 |

## Outcomes by arm

| arm | runs | outcomes |
|---|---|---|
| C | 1 | completed 1 |

## Judgments

Conditions: rubric_version v0, judge_model gpt-6-sol, protocol_digest 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23, runtime_digest 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c.

| judgment | run | arm | status | verdicts by visibility | rubric | judge model | protocol digest | runtime digest |
|---|---|---|---|---|---|---|---|---|
| J-20261228T150717Z-567630eb | 09-SWECLAR-005-C-r2 | C | valid | hidden: correct 2, incorrect 1, partial 2 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |

## Judgments under other conditions (exploratory, in no tally)

None.

## Verdicts by arm and visibility: each run's valid judgment 1

1 run(s) have one. A run's judgments are taken in the order they started (to the second, then by judgment id).

Conditions: rubric_version v0, judge_model gpt-6-sol, protocol_digest 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23, runtime_digest 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c.

| arm | visibility | correct | partial | incorrect | missing |
|---|---|---|---|---|---|
| C | hidden | 2 | 2 | 1 | 0 |

## Ledger

| limit | used (observed calls) | limit | unobserved calls | enforced |
|---|---|---|---|---|
| pilot_candidate_calls | 9 | 66 | 0 | yes |
| pilot_evaluator_calls | 14 | 288 | 0 | yes |
| pilot_judgments | 1 | 15 | 0 | yes |
| pilot_wall_seconds | 1640.745 | 57600 | 0 | yes |
| pilot_candidate_cost_usd | 6.469044 | 100 | 0 | yes |
| pilot_evaluator_tokens | 241212 | 11000000 | 0 | yes |

## Usage per call

| where | role | call | wall seconds | input tokens | output tokens | cost estimate (USD) |
|---|---|---|---|---|---|---|
| 09-SWECLAR-005-C-r2 | candidate | 1 | 26.64 (measured) | 4 (measured) | 731 (measured) | 0.15354840000000003 (derived) |
| 09-SWECLAR-005-C-r2 | candidate | 2 | 33.798 (measured) | 4 (measured) | 1115 (measured) | 0.25976720000000003 (derived) |
| 09-SWECLAR-005-C-r2 | candidate | 3 | 34.544 (measured) | 4 (measured) | 1557 (measured) | 0.3599526 (derived) |
| 09-SWECLAR-005-C-r2 | candidate | 4 | 35.113 (measured) | 4 (measured) | 1589 (measured) | 0.46465829999999997 (derived) |
| 09-SWECLAR-005-C-r2 | candidate | 5 | 19.396 (measured) | 6 (measured) | 2624 (measured) | 0.5098990999999999 (derived) |
| 09-SWECLAR-005-C-r2 | candidate | 6 | 1275.131 (measured) | 4 (measured) | 452 (measured) | 0.8983969 (derived) |
| 09-SWECLAR-005-C-r2 | candidate | 7 | 53.375 (measured) | 6 (measured) | 355 (measured) | 1.0962762000000004 (derived) |
| 09-SWECLAR-005-C-r2 | candidate | 8 | 48.097 (measured) | 6 (measured) | 389 (measured) | 1.2775147000000004 (derived) |
| 09-SWECLAR-005-C-r2 | candidate | 9 | 44.075 (measured) | 6 (measured) | 883 (measured) | 1.4490302000000004 (derived) |
| 09-SWECLAR-005-C-r2 | client | C001/1 | 6.435 (measured) | 12137 (measured) | 522 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r2 | supervisor | C001/1 | 3.316 (measured) | 12917 (measured) | 166 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r2 | client | C002/1 | 6.892 (measured) | 13251 (measured) | 708 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r2 | supervisor | C002/1 | 3.863 (measured) | 14046 (measured) | 261 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r2 | client | C003/1 | 5.603 (measured) | 14698 (measured) | 468 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r2 | supervisor | C003/1 | 1.778 (measured) | 15320 (measured) | 143 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r2 | client | C004/1 | 2.159 (measured) | 15997 (measured) | 180 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r2 | supervisor | C004/1 | 1.299 (measured) | 16511 (measured) | 71 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r2 | client | C005/1 | 4.375 (measured) | 16277 (measured) | 235 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r2 | supervisor | C005/1 | 2.086 (measured) | 16821 (measured) | 129 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r2 | client | C006/1 | 2.544 (measured) | 16547 (measured) | 204 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r2 | supervisor | C006/1 | 1.797 (measured) | 17063 (measured) | 156 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r2 | client | C007/1 | 2.805 (measured) | 16811 (measured) | 153 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r2 | supervisor | C007/1 | 1.566 (measured) | 17343 (measured) | 110 (measured) | unobserved (unavailable) |
| J-20261228T150717Z-567630eb | judge | 1 | 24.058 (measured) | 18228 (measured) | 3739 (measured) | unobserved (unavailable) |

## What this is

A development pilot of three tasks, k = 1 run per task and arm. It reports no aggregate score, and it supports no claim that one arm, Roz Gate's included, is better than another.
