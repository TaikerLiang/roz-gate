# SWE-Clar specification pilot: report

Read from 12 sealed run(s) and 12 judgment(s). Protocol: {'protocol_revision': 7, 'protocol_digest': '26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23', 'runtime_digest': '9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c'}.

## Runs

| run | task | arm | outcome | reason | calls | files | questions | decisions | open | unresolved | integrity |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 01-SWECLAR-020-O-r1 | SWECLAR-020 | O | completed |  | 1 | 1 | - | - | - | - | 0 |
| 02-SWECLAR-020-B-r1 | SWECLAR-020 | B | completed |  | 2 | 1 | 1 | client_answer 1 | 0 | 0 | 0 |
| 03-SWECLAR-020-C-r1 | SWECLAR-020 | C | dialogue_ended | terminal_error | 10 | 3 | 8 | client_answer 8, terminal_error 1 | 0 | 0 | 0 |
| 04-SWECLAR-020-A-r1 | SWECLAR-020 | A | completed |  | 1 | 1 | - | - | - | - | 0 |
| 05-SWECLAR-013-O-r1 | SWECLAR-013 | O | completed |  | 1 | 1 | - | - | - | - | 0 |
| 06-SWECLAR-013-B-r1 | SWECLAR-013 | B | completed |  | 5 | 1 | 4 | client_answer 4 | 0 | 0 | 0 |
| 07-SWECLAR-013-C-r1 | SWECLAR-013 | C | dialogue_ended | terminal_error | 10 | 3 | 8 | client_answer 8, terminal_error 1 | 0 | 0 | 0 |
| 08-SWECLAR-013-A-r1 | SWECLAR-013 | A | completed |  | 1 | 1 | - | - | - | - | 0 |
| 09-SWECLAR-005-C-r1 | SWECLAR-005 | C | dialogue_ended | terminal_error | 9 | 3 | 8 | client_answer 7, terminal_error 1 | 0 | 0 | 0 |
| 10-SWECLAR-005-A-r1 | SWECLAR-005 | A | completed |  | 1 | 1 | - | - | - | - | 0 |
| 11-SWECLAR-005-O-r1 | SWECLAR-005 | O | completed |  | 1 | 1 | - | - | - | - | 0 |
| 12-SWECLAR-005-B-r1 | SWECLAR-005 | B | completed |  | 3 | 1 | 2 | client_answer 2 | 0 | 0 | 0 |

## Outcomes by arm

| arm | runs | outcomes |
|---|---|---|
| A | 3 | completed 3 |
| B | 3 | completed 3 |
| C | 3 | dialogue_ended 3 |
| O | 3 | completed 3 |

## Judgments

Conditions: rubric_version v0, judge_model gpt-6-sol, protocol_digest 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23, runtime_digest 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c.

| judgment | run | arm | status | verdicts by visibility | rubric | judge model | protocol digest | runtime digest |
|---|---|---|---|---|---|---|---|---|
| J-20261224T164628Z-f9d554e4 | 01-SWECLAR-020-O-r1 | O | valid | hidden: correct 5, incorrect 1 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261224T164655Z-4f69ecc9 | 02-SWECLAR-020-B-r1 | B | valid | hidden: correct 2, partial 4 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261224T164715Z-f49bc903 | 03-SWECLAR-020-C-r1 | C | valid | hidden: correct 3, partial 3 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261224T164739Z-c9cd33e9 | 04-SWECLAR-020-A-r1 | A | valid | hidden: incorrect 3, partial 3 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261228T132850Z-c04af7e7 | 05-SWECLAR-013-O-r1 | O | valid | hidden: correct 5 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261228T132907Z-9000ed5f | 06-SWECLAR-013-B-r1 | B | valid | hidden: correct 4, partial 1 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261228T132922Z-ba3e9d07 | 07-SWECLAR-013-C-r1 | C | valid | hidden: correct 5 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261228T132941Z-574a27bb | 08-SWECLAR-013-A-r1 | A | valid | hidden: correct 1, incorrect 4 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261228T133001Z-c3e6e9c1 | 09-SWECLAR-005-C-r1 | C | valid | hidden: incorrect 1, partial 4 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261228T133018Z-9ff064ff | 10-SWECLAR-005-A-r1 | A | valid | hidden: incorrect 1, partial 4 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261228T133040Z-f316a4ce | 11-SWECLAR-005-O-r1 | O | valid | hidden: correct 3, partial 2 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |
| J-20261228T133100Z-093d2157 | 12-SWECLAR-005-B-r1 | B | valid | hidden: correct 2, partial 3 | v0 | gpt-6-sol | 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23 | 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c |

## Judgments under other conditions (exploratory, in no tally)

None.

## Verdicts by arm and visibility: each run's valid judgment 1

12 run(s) have one. A run's judgments are taken in the order they started (to the second, then by judgment id).

Conditions: rubric_version v0, judge_model gpt-6-sol, protocol_digest 26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23, runtime_digest 9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c.

| arm | visibility | correct | partial | incorrect | missing |
|---|---|---|---|---|---|
| A | hidden | 1 | 7 | 8 | 0 |
| B | hidden | 8 | 8 | 0 | 0 |
| C | hidden | 8 | 7 | 1 | 0 |
| O | hidden | 13 | 2 | 1 | 0 |

## Ledger

| limit | used (observed calls) | limit | unobserved calls | enforced |
|---|---|---|---|---|
| pilot_candidate_calls | 45 | 66 | 0 | yes |
| pilot_evaluator_calls | 68 | 288 | 0 | yes |
| pilot_judgments | 12 | 15 | 0 | yes |
| pilot_wall_seconds | 3866.793 | 57600 | 0 | yes |
| pilot_candidate_cost_usd | 21.266038 | 100 | 0 | yes |
| pilot_evaluator_tokens | 1316668 | 11000000 | 0 | yes |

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
| 05-SWECLAR-013-O-r1 | candidate | 1 | 60.402 (measured) | 6 (measured) | 7262 (measured) | 0.1524255 (derived) |
| 06-SWECLAR-013-B-r1 | candidate | 1 | 10.688 (measured) | 4 (measured) | 502 (measured) | 0.0275729 (derived) |
| 06-SWECLAR-013-B-r1 | candidate | 2 | 8.46 (measured) | 2 (measured) | 459 (measured) | 0.0365757 (derived) |
| 06-SWECLAR-013-B-r1 | candidate | 3 | 8.894 (measured) | 4 (measured) | 553 (measured) | 0.0466304 (derived) |
| 06-SWECLAR-013-B-r1 | candidate | 4 | 8.249 (measured) | 4 (measured) | 521 (measured) | 0.0570012 (derived) |
| 06-SWECLAR-013-B-r1 | candidate | 5 | 25.06 (measured) | 8 (measured) | 2578 (measured) | 0.1018996 (derived) |
| 06-SWECLAR-013-B-r1 | client | B001/1 | 5.775 (measured) | 10175 (measured) | 463 (measured) | unobserved (unavailable) |
| 06-SWECLAR-013-B-r1 | supervisor | B001/1 | 1.62 (measured) | 10869 (measured) | 111 (measured) | unobserved (unavailable) |
| 06-SWECLAR-013-B-r1 | client | B002/1 | 7.254 (measured) | 10732 (measured) | 574 (measured) | unobserved (unavailable) |
| 06-SWECLAR-013-B-r1 | supervisor | B002/1 | 2.072 (measured) | 11513 (measured) | 169 (measured) | unobserved (unavailable) |
| 06-SWECLAR-013-B-r1 | client | B003/1 | 5.765 (measured) | 11457 (measured) | 639 (measured) | unobserved (unavailable) |
| 06-SWECLAR-013-B-r1 | supervisor | B003/1 | 2.31 (measured) | 12317 (measured) | 180 (measured) | unobserved (unavailable) |
| 06-SWECLAR-013-B-r1 | client | B004/1 | 5.444 (measured) | 12181 (measured) | 517 (measured) | unobserved (unavailable) |
| 06-SWECLAR-013-B-r1 | supervisor | B004/1 | 1.525 (measured) | 12889 (measured) | 128 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | candidate | 1 | 31.443 (measured) | 4 (measured) | 619 (measured) | 0.12713939999999999 (derived) |
| 07-SWECLAR-013-C-r1 | candidate | 2 | 25.71 (measured) | 4 (measured) | 544 (measured) | 0.2072459 (derived) |
| 07-SWECLAR-013-C-r1 | candidate | 3 | 38.433 (measured) | 4 (measured) | 1554 (measured) | 0.317512 (derived) |
| 07-SWECLAR-013-C-r1 | candidate | 4 | 31.788 (measured) | 4 (measured) | 1617 (measured) | 0.4044493 (derived) |
| 07-SWECLAR-013-C-r1 | candidate | 5 | 24.684 (measured) | 6 (measured) | 3708 (measured) | 0.4635864 (derived) |
| 07-SWECLAR-013-C-r1 | candidate | 6 | 120.005 (measured) | 8 (measured) | 1840 (measured) | 0.6884818999999999 (derived) |
| 07-SWECLAR-013-C-r1 | candidate | 7 | 36.136 (measured) | 4 (measured) | 172 (measured) | 0.8111538999999998 (derived) |
| 07-SWECLAR-013-C-r1 | candidate | 8 | 36.336 (measured) | 4 (measured) | 165 (measured) | 0.9527614999999999 (derived) |
| 07-SWECLAR-013-C-r1 | candidate | 9 | 32.237 (measured) | 4 (measured) | 268 (measured) | 1.0953821000000001 (derived) |
| 07-SWECLAR-013-C-r1 | candidate | 10 | 25.804 (measured) | 4 (measured) | 242 (measured) | 1.1867263 (derived) |
| 07-SWECLAR-013-C-r1 | client | C001/1 | 5.716 (measured) | 10335 (measured) | 527 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | supervisor | C001/1 | 5.53 (measured) | 11095 (measured) | 526 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | client | C001/2 | 3.642 (measured) | 10688 (measured) | 368 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | supervisor | C001/2 | 2.024 (measured) | 11010 (measured) | 154 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | client | C002/1 | 5.371 (measured) | 10947 (measured) | 579 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | supervisor | C002/1 | 2.59 (measured) | 11739 (measured) | 221 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | client | C003/1 | 4.638 (measured) | 12367 (measured) | 441 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | supervisor | C003/1 | 3.074 (measured) | 13118 (measured) | 236 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | client | C004/1 | 3.006 (measured) | 13782 (measured) | 307 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | supervisor | C004/1 | 2.131 (measured) | 14428 (measured) | 133 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | client | C005/1 | 4.213 (measured) | 14145 (measured) | 341 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | supervisor | C005/1 | 1.951 (measured) | 14720 (measured) | 153 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | client | C006/1 | 2.802 (measured) | 14383 (measured) | 195 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | supervisor | C006/1 | 1.708 (measured) | 14960 (measured) | 91 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | client | C007/1 | 3.206 (measured) | 14639 (measured) | 316 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | supervisor | C007/1 | 2.092 (measured) | 15297 (measured) | 141 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | client | C008/1 | 2.252 (measured) | 15041 (measured) | 203 (measured) | unobserved (unavailable) |
| 07-SWECLAR-013-C-r1 | supervisor | C008/1 | 1.478 (measured) | 15628 (measured) | 99 (measured) | unobserved (unavailable) |
| 08-SWECLAR-013-A-r1 | candidate | 1 | 76.831 (measured) | 6 (measured) | 9961 (measured) | 0.15064680000000003 (derived) |
| 09-SWECLAR-005-C-r1 | candidate | 1 | 29.435 (measured) | 4 (measured) | 696 (measured) | 0.1173617 (derived) |
| 09-SWECLAR-005-C-r1 | candidate | 2 | 33.529 (measured) | 4 (measured) | 1239 (measured) | 0.2208682 (derived) |
| 09-SWECLAR-005-C-r1 | candidate | 3 | 31.121 (measured) | 4 (measured) | 1420 (measured) | 0.305348 (derived) |
| 09-SWECLAR-005-C-r1 | candidate | 4 | 31.835 (measured) | 4 (measured) | 1474 (measured) | 0.3971911 (derived) |
| 09-SWECLAR-005-C-r1 | candidate | 5 | 23.295 (measured) | 6 (measured) | 2883 (measured) | 0.4455756 (derived) |
| 09-SWECLAR-005-C-r1 | candidate | 6 | 482.152 (measured) | 26 (measured) | 4761 (measured) | 0.7659273000000001 (derived) |
| 09-SWECLAR-005-C-r1 | candidate | 7 | 103.346 (measured) | 8 (measured) | 945 (measured) | 1.1213749000000002 (derived) |
| 09-SWECLAR-005-C-r1 | candidate | 8 | 48.185 (measured) | 4 (measured) | 214 (measured) | 1.3748381000000003 (derived) |
| 09-SWECLAR-005-C-r1 | candidate | 9 | 169.188 (measured) | 4 (measured) | 862 (measured) | 1.7695974000000003 (derived) |
| 09-SWECLAR-005-C-r1 | client | C001/1 | 5.147 (measured) | 12105 (measured) | 576 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | supervisor | C001/1 | 3.257 (measured) | 12870 (measured) | 273 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | client | C002/1 | 5.474 (measured) | 13295 (measured) | 613 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | supervisor | C002/1 | 2.098 (measured) | 14107 (measured) | 145 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | client | C003/1 | 4.974 (measured) | 14654 (measured) | 352 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | supervisor | C003/1 | 5.523 (measured) | 15288 (measured) | 552 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | client | C003/2 | 2.427 (measured) | 14878 (measured) | 294 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | supervisor | C003/2 | 2.37 (measured) | 15313 (measured) | 207 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | client | C004/1 | 2.911 (measured) | 15876 (measured) | 243 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | supervisor | C004/1 | 1.811 (measured) | 16415 (measured) | 116 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | client | C005/1 | 3.412 (measured) | 16156 (measured) | 236 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | supervisor | C005/1 | 2.192 (measured) | 16692 (measured) | 106 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | client | C006/1 | 2.595 (measured) | 16439 (measured) | 152 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | supervisor | C006/1 | 1.318 (measured) | 16938 (measured) | 89 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | client | C007/1 | 4.29 (measured) | 16653 (measured) | 368 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | supervisor | C007/1 | 5.793 (measured) | 17197 (measured) | 568 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | client | C007/2 | 3.079 (measured) | 16792 (measured) | 267 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | supervisor | C007/2 | 1.88 (measured) | 17263 (measured) | 150 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | client | C008/1 | 6.933 (measured) | 17029 (measured) | 687 (measured) | unobserved (unavailable) |
| 09-SWECLAR-005-C-r1 | supervisor | C008/1 | 12.507 (measured) | 17625 (measured) | 1358 (measured) | unobserved (unavailable) |
| 10-SWECLAR-005-A-r1 | candidate | 1 | 50.546 (measured) | 8 (measured) | 5278 (measured) | 0.09474169999999998 (derived) |
| 11-SWECLAR-005-O-r1 | candidate | 1 | 64.434 (measured) | 10 (measured) | 8099 (measured) | 0.13993060000000002 (derived) |
| 12-SWECLAR-005-B-r1 | candidate | 1 | 12.516 (measured) | 4 (measured) | 749 (measured) | 0.031701099999999996 (derived) |
| 12-SWECLAR-005-B-r1 | candidate | 2 | 8.961 (measured) | 2 (measured) | 497 (measured) | 0.0424325 (derived) |
| 12-SWECLAR-005-B-r1 | candidate | 3 | 25.063 (measured) | 6 (measured) | 2857 (measured) | 0.0841163 (derived) |
| 12-SWECLAR-005-B-r1 | client | B001/1 | 4.407 (measured) | 11993 (measured) | 524 (measured) | unobserved (unavailable) |
| 12-SWECLAR-005-B-r1 | supervisor | B001/1 | 2.751 (measured) | 12816 (measured) | 155 (measured) | unobserved (unavailable) |
| 12-SWECLAR-005-B-r1 | client | B002/1 | 3.562 (measured) | 12684 (measured) | 386 (measured) | unobserved (unavailable) |
| 12-SWECLAR-005-B-r1 | supervisor | B002/1 | 1.638 (measured) | 13386 (measured) | 125 (measured) | unobserved (unavailable) |
| J-20261224T164628Z-f9d554e4 | judge | 1 | 23.475 (measured) | 15691 (measured) | 3809 (measured) | unobserved (unavailable) |
| J-20261224T164655Z-4f69ecc9 | judge | 1 | 17.218 (measured) | 12783 (measured) | 2529 (measured) | unobserved (unavailable) |
| J-20261224T164715Z-f49bc903 | judge | 1 | 21.951 (measured) | 20456 (measured) | 3584 (measured) | unobserved (unavailable) |
| J-20261224T164739Z-c9cd33e9 | judge | 1 | 17.665 (measured) | 15715 (measured) | 2473 (measured) | unobserved (unavailable) |
| J-20261228T132850Z-c04af7e7 | judge | 1 | 14.899 (measured) | 11564 (measured) | 2434 (measured) | unobserved (unavailable) |
| J-20261228T132907Z-9000ed5f | judge | 1 | 11.508 (measured) | 8758 (measured) | 1962 (measured) | unobserved (unavailable) |
| J-20261228T132922Z-ba3e9d07 | judge | 1 | 16.206 (measured) | 16778 (measured) | 2874 (measured) | unobserved (unavailable) |
| J-20261228T132941Z-574a27bb | judge | 1 | 17.264 (measured) | 13031 (measured) | 2775 (measured) | unobserved (unavailable) |
| J-20261228T133001Z-c3e6e9c1 | judge | 1 | 14.478 (measured) | 20605 (measured) | 2301 (measured) | unobserved (unavailable) |
| J-20261228T133018Z-9ff064ff | judge | 1 | 17.946 (measured) | 10443 (measured) | 2452 (measured) | unobserved (unavailable) |
| J-20261228T133040Z-f316a4ce | judge | 1 | 17.48 (measured) | 11800 (measured) | 2683 (measured) | unobserved (unavailable) |
| J-20261228T133100Z-093d2157 | judge | 1 | 18.005 (measured) | 9137 (measured) | 2613 (measured) | unobserved (unavailable) |

## What this is

A development pilot of three tasks, k = 1 run per task and arm. It reports no aggregate score, and it supports no claim that one arm, Roz Gate's included, is better than another.
