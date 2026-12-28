# SWE-Clar specification pilot: report

Read from 4 sealed run(s) and 4 judgment(s). Protocol: {'protocol_revision': 7, 'protocol_digest': '26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23', 'runtime_digest': '9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c'}.

## Runs

| run | task | arm | outcome | reason | calls | files | questions | decisions | open | unresolved | integrity |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 01-SWECLAR-020-O-r1 | SWECLAR-020 | O | completed |  | 1 | 1 | - | - | - | - | 0 |
| 02-SWECLAR-020-B-r1 | SWECLAR-020 | B | completed |  | 2 | 1 | 1 | client_answer 1 | 0 | 0 | 0 |
| 03-SWECLAR-020-C-r1 | SWECLAR-020 | C | dialogue_ended | terminal_error | 10 | 3 | 8 | client_answer 8, terminal_error 1 | 0 | 0 | 0 |
| 04-SWECLAR-020-A-r1 | SWECLAR-020 | A | completed |  | 1 | 1 | - | - | - | - | 0 |

## Outcomes by arm

| arm | runs | outcomes |
|---|---|---|
| A | 1 | completed 1 |
| B | 1 | completed 1 |
| C | 1 | dialogue_ended 1 |
| O | 1 | completed 1 |

## Judgments

Conditions: rubric_version v0, judge_model gpt-6-sol, protocol_digest 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23, runtime_digest 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c.

| judgment | run | arm | status | verdicts by visibility | rubric | judge model | protocol digest | runtime digest |
|---|---|---|---|---|---|---|---|---|
| J-20261224T164628Z-f9d554e4 | 01-SWECLAR-020-O-r1 | O | valid | hidden: correct 5, incorrect 1 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261224T164655Z-4f69ecc9 | 02-SWECLAR-020-B-r1 | B | valid | hidden: correct 2, partial 4 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261224T164715Z-f49bc903 | 03-SWECLAR-020-C-r1 | C | valid | hidden: correct 3, partial 3 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261224T164739Z-c9cd33e9 | 04-SWECLAR-020-A-r1 | A | valid | hidden: incorrect 3, partial 3 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |

## Judgments under other conditions (exploratory, in no tally)

None.

## Verdicts by arm and visibility: each run's valid judgment 1

4 run(s) have one. A run's judgments are taken in the order they started (to the second, then by judgment id).

Conditions: rubric_version v0, judge_model gpt-6-sol, protocol_digest 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23, runtime_digest 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c.

| arm | visibility | correct | partial | incorrect | missing |
|---|---|---|---|---|---|
| A | hidden | 0 | 3 | 3 | 0 |
| B | hidden | 2 | 4 | 0 | 0 |
| C | hidden | 3 | 3 | 0 | 0 |
| O | hidden | 5 | 0 | 1 | 0 |

## Ledger

| limit | used (observed calls) | limit | unobserved calls | enforced |
|---|---|---|---|---|
| pilot_candidate_calls | 14 | 66 | 0 | yes |
| pilot_evaluator_calls | 18 | 288 | 0 | yes |
| pilot_judgments | 4 | 15 | 0 | yes |
| pilot_wall_seconds | 1842.703 | 57600 | 0 | yes |
| pilot_candidate_cost_usd | 7.527843 | 100 | 0 | yes |
| pilot_evaluator_tokens | 483185 | 11000000 | 0 | yes |

## Usage per call

| where | role | call | wall seconds | input tokens | output tokens | cost estimate (USD) |
|---|---|---|---|---|---|---|
| 01-SWECLAR-020-O-r1 | candidate | 1 | 56.272 (measured) | 4 (measured) | 8067 (measured) | 0.136262 (derived) |
| 02-SWECLAR-020-B-r1 | candidate | 1 | 17.042 (measured) | 6 (measured) | 1130 (measured) | 0.04741 (derived) |
| 02-SWECLAR-020-B-r1 | candidate | 2 | 27.937 (measured) | 4 (measured) | 3281 (measured) | 0.0992857 (derived) |
| 02-SWECLAR-020-B-r1 | client | B001/1 | 10.069 (measured) | 19185 (measured) | 1036 (measured) | unobserved (unavailable) |
| 02-SWECLAR-020-B-r1 | supervisor | B001/1 | 2.262 (measured) | 20523 (measured) | 239 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | candidate | 1 | 33.998 (measured) | 4 (measured) | 390 (measured) | 0.15401430000000005 (derived) |
| 03-SWECLAR-020-C-r1 | candidate | 2 | 29.002 (measured) | 4 (measured) | 498 (measured) | 0.25468730000000006 (derived) |
| 03-SWECLAR-020-C-r1 | candidate | 3 | 31.596 (measured) | 4 (measured) | 1107 (measured) | 0.36454030000000004 (derived) |
| 03-SWECLAR-020-C-r1 | candidate | 4 | 35.09 (measured) | 4 (measured) | 1556 (measured) | 0.4525484 (derived) |
| 03-SWECLAR-020-C-r1 | candidate | 5 | 30.88 (measured) | 4 (measured) | 1374 (measured) | 0.5440254000000001 (derived) |
| 03-SWECLAR-020-C-r1 | candidate | 6 | 27.712 (measured) | 6 (measured) | 3987 (measured) | 0.6077841000000002 (derived) |
| 03-SWECLAR-020-C-r1 | candidate | 7 | 1238.12 (measured) | 4 (measured) | 324 (measured) | 0.9854914 (derived) |
| 03-SWECLAR-020-C-r1 | candidate | 8 | 27.074 (measured) | 4 (measured) | 180 (measured) | 1.1172622 (derived) |
| 03-SWECLAR-020-C-r1 | candidate | 9 | 28.992 (measured) | 4 (measured) | 273 (measured) | 1.2314195 (derived) |
| 03-SWECLAR-020-C-r1 | candidate | 10 | 34.593 (measured) | 4 (measured) | 242 (measured) | 1.3714461 (derived) |
| 03-SWECLAR-020-C-r1 | client | C001/1 | 7.998 (measured) | 18856 (measured) | 689 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | supervisor | C001/1 | 5.858 (measured) | 19692 (measured) | 521 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | client | C002/1 | 6.912 (measured) | 19592 (measured) | 825 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | supervisor | C002/1 | 2.648 (measured) | 20432 (measured) | 274 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | client | C003/1 | 4.75 (measured) | 20715 (measured) | 572 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | supervisor | C003/1 | 2.781 (measured) | 21626 (measured) | 244 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | client | C004/1 | 4.793 (measured) | 22217 (measured) | 380 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | supervisor | C004/1 | 2.366 (measured) | 22869 (measured) | 168 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | client | C005/1 | 5.629 (measured) | 23318 (measured) | 655 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | supervisor | C005/1 | 1.621 (measured) | 24125 (measured) | 119 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | client | C006/1 | 3.461 (measured) | 23797 (measured) | 181 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | supervisor | C006/1 | 2.478 (measured) | 24369 (measured) | 105 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | client | C007/1 | 1.821 (measured) | 24043 (measured) | 181 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | supervisor | C007/1 | 2.224 (measured) | 24668 (measured) | 109 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | client | C008/1 | 2.254 (measured) | 24411 (measured) | 218 (measured) | unobserved (unavailable) |
| 03-SWECLAR-020-C-r1 | supervisor | C008/1 | 2.259 (measured) | 24997 (measured) | 194 (measured) | unobserved (unavailable) |
| 04-SWECLAR-020-A-r1 | candidate | 1 | 71.902 (measured) | 8 (measured) | 8942 (measured) | 0.1616664 (derived) |
| J-20261224T164628Z-f9d554e4 | judge | 1 | 23.475 (measured) | 15691 (measured) | 3809 (measured) | unobserved (unavailable) |
| J-20261224T164655Z-4f69ecc9 | judge | 1 | 17.218 (measured) | 12783 (measured) | 2529 (measured) | unobserved (unavailable) |
| J-20261224T164715Z-f49bc903 | judge | 1 | 21.951 (measured) | 20456 (measured) | 3584 (measured) | unobserved (unavailable) |
| J-20261224T164739Z-c9cd33e9 | judge | 1 | 17.665 (measured) | 15715 (measured) | 2473 (measured) | unobserved (unavailable) |

## What this is

A development pilot of three tasks, k = 1 run per task and arm. It reports no aggregate score, and it supports no claim that one arm, Roz Gate's included, is better than another.
