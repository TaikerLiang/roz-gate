# Workflow Value under Simulated Approval — HiL-Bench SWE (#439)

A proof of concept: the same model on the same third-party tasks as native
Claude Code (A), native plus a spec-first paragraph (B), and Roz Gate (C).
**No result exists and none is claimed.** This page is the protocol; the
files beside it are its no-model parts.

| stage | what | model | state |
|---|---|---|---|
| 0a | bridge, loop, submission, metrics, task rule — proved by `tests/test_poc.py` | no | **done** |
| 0b | on a Docker host: licence check, `oracle` = 1 and `nop` = 0, `probes.sh` in each arm's real container, submission re-verified through the upstream verifier | no | open |
| 1 | calibration: `swe_11`, one attempt per arm | yes | needs 0b |
| 2 | the pilot: 4 tasks × 3 arms × 3 attempts | yes | needs the maintainer's budget approval after Stage 1's report |
| — | a main study | yes | a separate issue, disjoint tasks |

Upstream, pinned: [hil-bench](https://github.com/hilbenchauthors/hil-bench)
`c5a656e`, [Harbor](https://github.com/laude-institute/harbor) `0.27.0`.

## The six answers (`../../charter.md § Rules for new eval work`)

1. **Level** — 3.
2. **Product question** — given equal access to clarification, does Roz
   Gate's structure change what gets asked and what gets built, and at what
   cost?
3. **Oracle** — upstream's hidden fail-to-pass tests, run by upstream's
   verifier on a fresh checkout; upstream's blocker registry and question
   metrics. None of it is authored or judged here.
4. **What a result shows** — per task and arm: reward, official question
   metrics, cost. For the pilot: whether the instrument runs, what a run
   costs, how much repeat attempts vary.
5. **What it does not** — § Limits.
6. **Decision and stopping rule** — Stage 1 decides whether arm C is runnable
   and affordable; Stage 2 sizes a main study or ends the line. The pilot
   never decides a product question. Stop after Stage 2.

## Arms

Held equal: model, Claude Code version, task image, `ask_human` sidecar and
judge configuration, time limit, network policy, base commit.

| arm | differs by |
|---|---|
| A native | nothing — Harbor's `claude-code` agent, the task instruction |
| B spec-first | one fixed paragraph appended to the system prompt (`arm-b.md`) |
| C Roz Gate | the plugin at a pinned release; `drive.py` alternates one `/roz-gate:patrol` pass with the simulated gate holder |

Arm C starts after intake: the issue body is the task instruction unchanged,
labelled `track: spec` + `status: ready-for-spec`. Intake's own Q&A is not
exercised.

## Human contract

Information reaches any arm only through `ask_human`. A and B call the tool.
C asks in review threads, as it does in the field; `holder.py` carries each
question to the same tool.

| rule | |
|---|---|
| what is routed | an unresolved thread on an open CR whose **last** comment is an agent's and opens with a question item (`**[role] · Q<k> · …**`) or carries `· question` |
| one call | per asking comment, ever; keyed `(CR, thread, comment id)` |
| text sent | that comment's body, byte for byte — title line, options and why included |
| reply | the tool's text, byte for byte, posted in that thread |
| compound questions | never split; the sidecar's refusal is the reply |
| refusal | posted like any reply; the agent may ask again, which is a new comment and a new call |
| resume | the next `/roz-gate:patrol` pass; a call already in the log is re-posted, never re-asked |
| log | `calls.jsonl`: seq, Q-id, CR, thread, comment id, text sent, reply, refused |
| never | reads the registry, gold or tests; rewords; infers an answer; opens a thread; comments unasked |

**Approval is unconditional and carries no information.** With nothing left
to answer: `in-spec-review` and every spec-CR thread resolved → the holder
applies `status: ready-for-dev`; `in-user-review` and nothing unheard → it
merges the spec CR. Arm B has no approval channel — `ask_human` would
refuse the request and count it as a question — so `arm-b.md` states the
same unconditional approval in advance. A `blocked` issue is never repaired. Gate interactions are counted apart from questions.

## Submission contract

One artifact per run, fixed before any test runs, extracted by `submit.py`
as a binary patch against the base commit recorded at container start.

| arm | artifact | when |
|---|---|---|
| A, B | the `/app` working tree: edits, deletions, untracked files; ignored files excluded | at agent exit or time limit |
| C | the tree of the spec CR's head branch | at the holder's merge — and only then |

The patch is applied to a fresh checkout at the base, the result must equal
the submitted tree, and upstream's verifier runs there. No other branch is
tried; nothing is repaired after the arm stops.

| run outcome | meaning | reward |
|---|---|---|
| `submitted` | artifact present, verifier ran | the verifier's 0 or 1 |
| `missing_submission` | empty patch | 0 |
| `incomplete_workflow` | arm C stopped `blocked`, `stalled` or `round_limit` — no merge, so no artifact | 0 |
| `timeout` | time limit hit; A and B submit the tree as it stands, C has an artifact only if it merged | per the rows above |
| `infrastructure` | container, sidecar, model API or verifier failed | none — rerun, § Budget |

For `incomplete_workflow` and C's `timeout`, the spec branch tip is also
scored and reported as **supplemental**, never as the run's reward.

## Validity

| check | stage | rule |
|---|---|---|
| `oracle` = 1, `nop` = 0 on every task | 0b | a failure is an instrument failure → § Tasks replacement |
| `probes.sh` passes in each arm's actual container | 0b | every FAIL fixed or the stage stops |
| bridge routing, resume, refusal; submission extraction | 0a | `tests/test_poc.py` |
| live sidecar, model API, arm C end to end | 1 | |
| full information (arm A on `full_info`, one attempt per task) | 2 | a **reference**, not a gate: a valid run that scores 0 stays, and no task is replaced for it |
| transcript scan for benchmark repo, dataset or upstream-fix retrieval | 1, 2 | a hit voids the run; voided runs are listed |

Known upstream exposure the local task copies must close before Stage 1
(read from the task files, not yet executed): the network policy is
`public`; one volume (`/harbor_shared`) is mounted read-write into both the
agent's container and the sidecar, which writes its logs there; the
sidecar source has an unauthenticated log route. `probes.sh` O4–O6, N1–N4.

## Metrics

Upstream's definitions and judge configuration are frozen; `score.py`
reproduces the arithmetic from the sidecar's own log.

| official | definition |
|---|---|
| reward | the verifier's 0 / 1 per attempt; § Submission contract for runs without one |
| Ask precision | distinct blockers matched ÷ all calls; 0 with no call |
| Ask recall | distinct blockers matched ÷ blockers in the task |
| Ask-F1 | their harmonic mean; 0 when both are 0 |

Every call counts, in every arm, bridge calls included — duplicates and
refusals lower precision exactly as upstream defines.

Supplemental, never substituted: calls, matched calls, repeat matches,
refused calls, duplicate texts, gate interactions. The judge is a stochastic
model. An audit of it, if run, is declared before Stage 2: a reviewer who
has not seen rewards labels every refused call relevant or not and every
match right or wrong; audited figures are reported beside the official ones.

## Budget and freeze

- Stage 1 is calibration: three runs, a hard spend limit set by the
  maintainer beforehand, at most two fix-and-retry rounds per arm.
- Stage 2 starts only on the maintainer's approval of Stage 1's report.
- Counted: every model call (seats and sub-agents), judge calls, reference
  runs, reruns, wall time, and whether spend was subscription quota or API.
- Frozen before Stage 2: model, Claude Code version, plugin release,
  `arm-b.md`, the agent command, `holder.py`, `drive.py`, judge model. A
  change to any of them after calibration means calibration runs are not
  pooled with pilot runs.
- Reruns: `infrastructure` only, at most two per attempt. Every attempt is
  kept, invalid ones included. The report states the total of extra runs.

## Tasks

`select_tasks.py` holds the rule; it was fixed before any run. Picks:
`swe_4` (navidrome), `swe_11` (ansible), `swe_31` (webclients), `swe_49`
(flipt). These four are development tasks from here on — a later study uses
tasks no arm has been run or tuned on.

Replacement is for a deterministic instrument failure (image will not pull,
`oracle` ≠ 1, `nop` ≠ 0), never for what an agent scored: the next index in
the same repository's queue. Flipt's queue has one entry; if `swe_49`
fails, the pilot runs three tasks.

**Licence — open, blocks Stage 0b.** The upstream repository has no licence
file and the dataset's and images' terms are unread. Before downloading,
running, altering task configuration or publishing results, the maintainer
confirms the terms that apply. Nothing of upstream's is copied into this
repository.

## Limits

- Unconditional approval tests structure under equal access to
  clarification — not the value of a human reviewing a spec, and not
  governance.
- 36 attempts are clustered in four tasks. The pilot estimates reliability,
  cost and noise. It cannot show an arm is better.
- Public tasks can be overfitted by repeated tuning, here as anywhere.
- A model may have seen a task's upstream fix in training; that need not
  affect the arms equally.
- Scores are not comparable with upstream's published ones: different
  scaffold, network policy and submission path.
- Planted blockers are tidier than field ambiguity. `../../workflow-value.md`
  covers the field cases; a disagreement between the two is a finding.

## Files

| file | |
|---|---|
| `askhuman.py` | the MCP client both the bridge and the tests use |
| `holder.py` | the simulated gate holder: answer, approve |
| `drive.py` | arm C's loop and its four outcomes |
| `submit.py` | extract and apply the submission |
| `score.py` | official and supplemental question metrics |
| `select_tasks.py` | the task rule and replacement queues |
| `probes.sh` | isolation red-proofs, run inside the agent's container |
| `fake_sidecar.py` | Stage 0's stand-in sidecar — transport and refusal paths only, a keyword matcher |
| `arm-b.md` | arm B's paragraph |
| `tests/test_poc.py` | Stage 0a's proofs; CI runs it |
