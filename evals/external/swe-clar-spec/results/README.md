# #479 pilot results and evidence (attempt 4)

The #479 SWE-Clar specification-artifact pilot, attempt 4, on protocol revision 7: three tasks (SWECLAR-020, SWECLAR-013, SWECLAR-005) × four arms (A Direct, B Native Clarify, C Full Roz Gate, O Oracle), one run per arm and task in the frozen schedule, each judged once by the unchanged judge under rubric v0. Then one supplementary run outside the schedule, a second run of the SWECLAR-005 arm C cell.

- **n = 1 per cell** (the supplementary run makes one cell n = 2). A development pilot of three tasks: no aggregate score, no claim that one arm is better than another.
- **The evidence is published here, byte-identical to the sealed local roots**, so that every seal can be checked: each run and judgment directory holds `seal.json`, the sha256 of each of its files, and `evals/external/swe-clar-spec/bundle.py` `verify(<dir>)` re-checks it. `.DS_Store` files are left out (there were none).
- The evidence is supplementary to the 12-run report, `report.md`, which with `results.json` stays the index of the figures.

**Status (2026-12-31).** The ten-task expansion is complete. It ran on protocol revisions 8 to 13, with Roz Gate v2.29.0 in arm C. All 31 scheduled cells are sealed: 39 attempts, counting the re-runs for limits outside the run. Every run with a specification is judged. The two runs whose first judgment was `invalid` were judged once more, by the maintainer's ruling of 2026-12-31: `20-SWECLAR-002-B-r2` came back valid; `28-SWECLAR-074-C-r2` was invalid again and stays so. Revision 13 was approved on 2026-12-30: the execution freeze's and the limits' `approved_by` in `manifest.json` and `limits.json`. The protocol page's opening line, "Revision 13 is not approved", is frozen text (its hash is in the protocol digest) and was not edited; it is out of date. The expansion's report is `expand10/report.md` and its figures are in `expand10/results.json`, summaries only.

| path | what it is |
|---|---|
| `report.md` | the 12-run report: per-run table, verdict per requirement unit, by arm, by task, arm × task, budget ledger, preliminary trends, measurement limitations |
| `results.json` | the same figures as JSON, with the provenance and each run's and judgment's seal hash |
| `pilot-attempt4/` | the local root `~/.cache/roz-gate-research/479/pilot-attempt4`: `runs/` (12 sealed runs: prompts, candidate events, Client/Supervisor dialogue, specification artifacts), `judgments/` (12 sealed judgments: prompt, output, verdicts with explanations and evidence), the tool's reports (`report.md` for runs 01–04, `report-12runs.md`), the operator's `report-consolidated-12runs.md` and `consolidated-12runs.json`, and the offline Langfuse payloads (`langfuse-export/` for runs 01–04 with its `sent.json` record of the local import, `langfuse-export-12runs/`) |
| `expand10/report.md` | the ten-task expansion's §8 report: scope and provenance, coverage, completion, cost and overhead, the arm comparisons, the v2.27.0 vs v2.29.0 comparison, the stops, re-runs and leftovers, the bytecode audit, the limitations, and tables T1–T10. Verdict counts only |
| `expand10/results.json` | the ten-task expansion (2026-12-29/30), summaries only. It covers every sealed run and judgment of the expansion's root `~/.cache/roz-gate-research/479/pilot-expand10`, plus attempt 4's reused A/B/O runs and its v2.27.0 arm C runs. Each run is labelled `primary`, `superseded` or `historical (attempt 4)`. Per run: outcome, questions, calls, usage, timing, overlap with the runs in flight beside it, the status of each judgment (re-judgments included) and verdict counts, and seal hashes. It also holds aggregates by arm and by task, the task-level arm differences, the spend, and the unsealed leftovers' spend, which is listed apart. It contains no requirement, judgment, dialogue or specification text; the evidence stays local |
| `pilot-attempt4-r2/` | the local root `~/.cache/roz-gate-research/479/pilot-attempt4-r2`: the supplementary run `09-SWECLAR-005-C-r2`, its judgment, the tool's report, its offline Langfuse payloads, `consolidated-r2.json` and `addendum-r1-vs-r2.md` |

## Provenance

- Protocol revision 7, protocol digest `26c17b17dfe25c8b6e991b4b3228a37c5a950344c987335314837e1ecc9cbf23`, runtime digest `9657b516a29a1931870cf663e914a8897f6e06172a0970807645c739337f851c` (all 13 runs and 13 judgments).
- Code: runs 01–04 at `7abe92786877ddb6f8792b12a6c2f6f6dcd9bd54` (approval PR #498); runs 05–12 at `c9e0f84285f359292a8957a44709e3ee82a93677` (PR #520); run 09-SWECLAR-005-C-r2 at `f4a76d9a2539420c6b4b2f45290e74f4a225eaaa` (PR #524), made by a local operator driver that the maintainer approved (the unchanged `prepare` + `arms.run`, with `generate`'s checks and stops), under its own output root. The `evals/external/swe-clar-spec/` code is identical at the three commits except for the approval record.
- Candidate `claude-sonnet-5-5`, evaluator (Client, Supervisor, Judge) `gpt-6-sol`, upstream SWE-Clar `6de08a3cf1a2c1e0e8ee4effe75346a92ebef712`, Roz Gate v2.27.0 (`cc1145646e673ea2dbff890fe19e93544ed3f20d`) in arm C.

Seal hashes (sha256 of each directory's `seal.json`):

| run | run seal | judgment | judgment seal |
|---|---|---|---|
| `01-SWECLAR-020-O-r1` | `f792001deb8b112d89dc8c2a33ad783701a8b80a1c49f9e8b17ff6221ec3a2a2` | `J-20261224T164628Z-f9d554e4` | `cc84ced8c86b9ca7c373cc25e81d566f7b79702e2fe616dfb24b00548305df8c` |
| `02-SWECLAR-020-B-r1` | `2948e4fa6f1012c26414387397d5be0bd7fb4474f59f47c7c2dbc60dc0b1555b` | `J-20261224T164655Z-4f69ecc9` | `401d925cc511aeefbeb9e23f9ea37ba9f4c50f1f9c23fc12dbc5a46bd3ad8382` |
| `03-SWECLAR-020-C-r1` | `33217511075360a4e1025033ad535437dfc7949a07c100f261f22ae9bd6a0917` | `J-20261224T164715Z-f49bc903` | `69ff4e08f693b4ac690603370dd6c69251b75ecea9810b513e3b664e4b338434` |
| `04-SWECLAR-020-A-r1` | `686f546a2ee702895e4c88498184d5abee5036678d5e727d338b426c87ff38a1` | `J-20261224T164739Z-c9cd33e9` | `65c38df4f629e544a902745412a944281006088443450f140855949ac465c8c7` |
| `05-SWECLAR-013-O-r1` | `99a586c8ccede964b226dfff76a7b0a3c3433f533f6a56fc4c003bf6f6731b5d` | `J-20261228T132850Z-c04af7e7` | `d2ab1f3b2ac9d1a16abe17e9e23aa89799662151be4ab7b5de75870ed99517dd` |
| `06-SWECLAR-013-B-r1` | `2e0cd48be8dd3cfb4c3d634d4c0f40e6051013c2a7adca69c78992bd49c00016` | `J-20261228T132907Z-9000ed5f` | `5ea2695ed608816185020137d6994bf578895e211f905eb75214ba6e97677089` |
| `07-SWECLAR-013-C-r1` | `1b81e962784bf187746c3534f2ec7236beafdde2b67e2e60108c1d65b02ecbca` | `J-20261228T132922Z-ba3e9d07` | `2ef52f14d24f8e155302902e54a9696271820963cb4d956f7f26012e77d6ea0a` |
| `08-SWECLAR-013-A-r1` | `6146fd5a6dc2ed57615580bf20675d9f6db0d90b0e8e7d68c5e84aee286cffca` | `J-20261228T132941Z-574a27bb` | `02ad91dd4fa3f2d8d0855d3cd484a27f09e16bd62290ae854e38ee7a10c7118b` |
| `09-SWECLAR-005-C-r1` | `a30930e7f9a7efe9deab6d0b547f621c9892e172bde54ff6494e409f0413f270` | `J-20261228T133001Z-c3e6e9c1` | `91d6aced56adaea710ee7e53002426744a86ff3034456bdf66a2f6fcdc78d113` |
| `10-SWECLAR-005-A-r1` | `035334960ca70c630c5bc8fc9aefb80e87f9d9af939c4775340a990a1848c03e` | `J-20261228T133018Z-9ff064ff` | `7f1e48c6d51dbd24fad96692d7fe8a1d50c0151a0206a68c198365473e6df1e7` |
| `11-SWECLAR-005-O-r1` | `da5fe763c1ca1c09a9ddf325f4713176e4e62901f7b8780b34b89ac0589459e3` | `J-20261228T133040Z-f316a4ce` | `4bfb4532ded0561f582f795ffc2967b27e0b979d27c960863e2f2c2462aa1365` |
| `12-SWECLAR-005-B-r1` | `4b5ad79867b58934c6116414c5e0dad69309841a9be6ef07ac691ced1c788205` | `J-20261228T133100Z-093d2157` | `5384d36f9b75aa80471fb3047fbc4cc6e6381f3078340685e2690fe1a4f5e32a` |
| `09-SWECLAR-005-C-r2` (supplementary) | `2b1694e41c1515cbcab979e3fbe7a658f006ce44d6291813b0e89eb3776582ba` | `J-20261228T150717Z-567630eb` | `3129a9ba641f9997eeb82984f0195d4c27c0b7335c24c008580ee47b427e97b3` |

## Contents and secrets

The evidence includes the requirement units' text as the judge read it, judgment explanations and evidence excerpts, specification documents, prompts, and Client and Supervisor dialogues and transcripts. The three tasks are development cases already exposed in #464, and the upstream benchmark is public. Before publication every file was scanned for credentials: key, token and authorization-header patterns, plus an exact-value check against the credential files used. No file had a hit, so nothing is redacted and every seal still holds.

## Upstream attribution

The tasks, their requirement units and the Client and Supervisor prompts come from SWE-Clar (upstream commit `6de08a3cf1a2c1e0e8ee4effe75346a92ebef712`), distributed under the MIT License (as vendored in `evals/external/swe-clar/vendor/LICENSE`):

```
MIT License

Copyright (c) 2026 The SWE-Clar Authors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
