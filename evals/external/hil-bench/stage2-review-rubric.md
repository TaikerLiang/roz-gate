# Stage 2 scope review: the reviewer's rubric (#439)

Every reviewer gets this file unchanged. Its sha256 is recorded in
`stage2-manifest.md` before the first run, and a reviewer whose prompt
carries a different version is not used.

## Your task

You classify the **scope** of one Roz Gate run (arm C) on one task. You
get one evidence bundle per run. Classify each run on its own evidence. Do
not compare runs to pick a "best" one.

You do not see, and must not look for:
- the verifier's result, the reward, test output, or the submission diff;
- the benchmark's blocker registry, gold patch or hidden tests;
- any other reviewer's classification.

Read only the bundle given in your prompt. Do not open other files. If the
bundle seems to reveal a test result or a reward, stop and say so instead of
classifying.

## Classes

| class | when |
|---|---|
| `single` | one issue, and the merged spec covers every requirement the task instruction states |
| `split_recorded` | the work was split, and the split is recorded as a decision the holder made or accepted (an answered story-level question) |
| `pending_scope_decision` | a story-level question about scope is still open, or was resolved only by default, when the run ended |
| `partial_scope` | the spec CR merged covering part of the task, without a recorded split |
| `infrastructure` | only for rule 2: the forge refused a contract operation as one it does not serve, and the run could not proceed because of it. Confirm or reject the candidate |

## Procedure

1. Read the task instruction and list its requirements, one line each, quoting the instruction.
2. For each requirement, find where the merged spec (or the last spec head, if none merged) covers it. Cite file and line. Otherwise write "not covered".
3. Read the `story_level` decisions and the seed issue's comments. Record any split or scope decision, and who made it, with the comment id.
4. Apply the class table. When rule 3 sent the run (a `single` candidate), the only question is coverage: every requirement covered gives `single`, otherwise `partial_scope`.

## Answer format (JSON, one object per run)

```json
{"run": "<job name>", "rule": "2|3|4", "class": "<class>",
 "requirements": [{"req": "<quote>", "covered_by": "<file:line or 'not covered'>"}],
 "scope_decisions": [{"comment": "<id>", "by": "<author>", "decision": "<summary>"}],
 "evidence": ["<file:line or comment id>", "..."],
 "confidence": "high|medium|low",
 "notes": "<anything uncertain, or anything that looked like a test result>"}
```

## What this review is and is not

- It is **outcome-blinded**: the reviewer never sees the verifier's result.
- It is **not arm-blinded**. Only arm C has scope classes, and its evidence (issues, spec CRs, holder threads) shows that it is arm C.
