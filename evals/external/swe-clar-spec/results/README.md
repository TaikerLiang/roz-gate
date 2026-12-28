# #479 pilot results (attempt 4, aggregates only)

The results of the 12 scheduled runs of the #479 SWE-Clar specification-artifact pilot (attempt 4, protocol revision 7): three tasks (SWECLAR-020, SWECLAR-013, SWECLAR-005) × four arms (A Direct, B Native Clarify, C Full Roz Gate, O Oracle), one run per arm and task, each judged once by the unchanged judge under rubric v0.

| file | what it is |
|---|---|
| `report.md` | the tables, the preliminary trends and the measurement limitations |
| `results.json` | the same figures per run, by arm, by task and in the budget ledger, with the provenance and the hashes |

- **n = 1 per cell.** A development pilot of three tasks: no aggregate score, no claim that one arm is better than another.
- **Aggregates only.** Ids, outcome classes, counts, usage, timing, a verdict per requirement-unit id, and hashes. No specification, dialogue, prompt, transcript, judgment text or requirement text is published here.
- **Raw evidence is local and not published; hashes identify it.** Each run's and judgment's sealed directory is identified by the sha256 of its `seal.json` (which lists every file's sha256) and each run's specification bundle by `bundle_sha256`.

The protocol, the arms, the outcome classes and the rubric are described in `../README.md` and `../rubric-v0.md`.
