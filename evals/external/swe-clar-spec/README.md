# Specification artifacts on SWE-Clar tasks (#479)

A pilot protocol: the same model writes a specification for the same
third-party task four ways, and an independent evaluator reads each one
against the task's reference requirements. Nothing is implemented and no
acceptance test is run.

**Revision 13 is not approved.** Attempt 4, on revision 7, ran the 12-run
pilot and one supplementary run; its results are in `results/`. The
protocol is frozen at revision 8, the ten-task expansion on Roz Gate
v2.29.0 (§ Revision 8), ran runs 01 to 04 and paused; revision 9 stops
counting interpreter bytecode as a workspace change and runs the rest in
parallel (§ Revision 9), and stopped after run 17 on the host's Docker
network pool; revision 10 runs four at once (§ Revision 10), and revision
11 counts no tokens for an evaluator call the provider refused for credit
(§ Revision 11); revision 11's run stopped on the evaluator's API key
spend limit, which revision 12 takes for a quota error, and the runs it
left are run once more (§ Revision 12); revision 12's run stopped on the
candidate's API usage limit, which revision 13 takes for a limit outside
the run, and each attempt is now re-run once for each such cause
(§ Revision 13). The
protocol is frozen at revision 13; the execution manifest freeze is
established and not approved (§ Two freezes). Attempt 1, on revision 4, was
aborted (§ Attempt 1); attempts 2 and 3, on revision 5, did not complete
(§ Attempt 2, § Attempt 3). Revision 6 runs arm C on the plugin's
forge-free commands (§ Rulings, 2026-12-23/24); revision 7 runs the
candidate on Claude Sonnet 5.5 (§ Rulings, 2026-12-24). This page is the protocol;
the files beside it are its model-free parts, built in four PRs. Three are
here: the protocol, the manifest and the two CLI adapters; the shared
Client/Supervisor adapter, the decision policy and arm C's trusted holder
(off arm C's path since revision 6); the four arms, the containers' command
lines, the sealed artifact and the judgment. Everything in them has run on scripted CLIs only, and never in a
container. The isolation probes, the live-preflight proposal and the report
are PR 4's.

Upstream, pinned: SWE-Clar `6de08a3cf1a2c1e0e8ee4effe75346a92ebef712`, used
unmodified, as in `../swe-clar/` (#464). Nothing here changes Roz Gate, or the
frozen `../hil-bench/` (#439) and `../swe-clar/` (#464).

## The six answers (`../../charter.md § Rules for new eval work`)

1. **Level** — 3 in its question, but this pilot produces no Level-3
   evidence: it tests whether the instrument works.
2. **Product question** — can specifications written by different workflows
   be compared, per reference requirement, on evidence a reader can check,
   with what each workflow costs beside it?
3. **Oracle** — SWE-Clar's own reference requirement units, authored
   upstream, for tasks whose contract the maintainer reviewed by the #476
   standard. The judge that reads a specification against them is a model:
   its output is validated (schema, and every quoted excerpt must occur in
   the specification) but not calibrated. That is a stated limit, not a
   trusted oracle.
4. **What a result shows** — that the pipeline runs end to end on real tasks;
   per task and arm, the verdict counts per requirement unit, the
   interactions, and the time and usage each CLI reported.
5. **What it does not** — § What is not claimed.
6. **Decision and stopping rule** — the decision is whether a
   specification-quality study is worth designing. Stop after the 12-run
   pilot: no run is added, repeated or replaced to improve a result.
   Revision 8 adds the maintainer's 31-run expansion (§ Revision 8) under the
   same rule.

## Two freezes

| freeze | state | what it fixes | who makes it |
|---|---|---|---|
| **protocol freeze** | established, `protocol_revision` 9 | the pins (the plugin at `v2.29.0` among them), the task selection and its judgment scope, the schedule, the frozen files (this page, the adapters, the policy, the arms and arm C's driver, the task-context loader, the sandbox command lines, the bundle, the judge and its rubric, `spec_eval.py`, the ledger, history, report and payload modules, the version check's CLIs), the limits other than `approved_by`, and one `protocol_digest` over all of these and the revision. Since revision 6 the holder, `arm_c_config.json`, #439's holder, forge server and client, `submit.py`, `askhuman.py` and the replay forge stub are not frozen: arm C runs none of them | `spec_eval.py freeze` writes the hashes; `check` verifies them |
| **execution manifest freeze** | **established, not approved**: it names revision 13's protocol digest and runtime digest (the candidate `claude-sonnet-5-5`), carries the sealed runs of revisions 8, 9, 11 and 12 (`carries`), and sets aside four runs (`set_aside`); its `approved_by` is empty | the protocol revision and digest the pilot runs on, the verified runtime configuration (`runtime_digest`: model identifiers, reasoning settings, CLI versions, the containers), the approved limits | the maintainer, and nobody else: no command here sets it |

The protocol freeze says what would be run. It authorizes nothing. A later PR
that changes a frozen file, the selection or the limits raises
`protocol_revision` and runs `freeze` again.

**An approval never survives a change of the protocol, or of the runtime
configuration.** Two guards hold that, each alone:

- `freeze` refuses while any approval stands: an established execution
  freeze, an `approved_by` on it, or an `approved_by` on the limits. It says
  to withdraw the approval and raise `protocol_revision`; it never withdraws
  one itself.
- The approval names what it approves, in `execution_freeze`:
  `protocol_revision`, `protocol_digest` and `runtime_digest`. `generate`
  recomputes both digests and refuses unless all three match. `check` prints
  the current digests.

`runtime_digest` is one sha256 over what the manifest records of each role
(CLI, model id, reasoning setting), over both CLI versions, and over the
containers (`containers`: images, CLI locations, networks, the names of the
credential variables). The protocol
digest does not cover these, so the live preflight can fill them in without
a new protocol revision; the approval then names the values it verified. An
installed CLI at another version than the recorded one is refused besides.

The execution manifest freeze comes into being only when all of these hold
(`manifest.json`, `execution_freeze.requires`): model-free preparation is
complete (all four PRs); a live preflight, itself separately approved, has
verified the models and both CLIs; every limit has a value and is approved;
and the maintainer formally approves the manifest at a named protocol
revision, protocol digest and runtime digest. Until then `generate` and
`judge` refuse. It is established with revision 13's digests and an
empty `approved_by`, as are the limits': `generate` refuses on those two
(`execution manifest freeze is not approved`, `limits are proposed`) and,
until a live call confirms it, on the candidate model (`candidate model is
not confirmed by a live preflight`), while the digests it names are still
checked.

## Rulings (the maintainer, 2026-12-15 to 2026-12-29)

- The tasks are SWECLAR-013, SWECLAR-005 and SWECLAR-020; the fallback order
  is SWECLAR-083, then SWECLAR-011, used only on the maintainer's ruling.
- A resource limit that has not been confirmed stays `null`.
- One recommendation follow-up per question. No infrastructure retry.
- Reasoning is each CLI's default: no reasoning setting is passed.
- No model fallback, anywhere.
- `generate` is forbidden before the models are verified and execution is
  authorized.
- An effective model or a usage figure that was not observed is recorded as
  `unavailable`, never inferred.
- **SWECLAR-020's known tension is recorded only and judged normally**
  (2026-12-16): against the reference requirements, like any other point,
  with no task-specific scoring exception.
- **Process and artifact are kept apart** (2026-12-16). The run records
  whether the candidate noticed an ambiguity, whether it asked the client,
  the option it recommended, and how the specification finally defines the
  point. Not asking the client never lowers the correctness verdict of the
  specification artifact by itself: a specification that guessed and matches
  the ground truth is judged correct on that requirement, and one that omits
  or misstates it is judged by the normal rubric. The judge receives neither
  the clarification history nor the arm identity.
- **Client/Supervisor and policy** (2026-12-16): the Supervisor's
  `client_answer` field is the policy's trigger; after a recommendation
  request, only a message that is nothing but the requested line skips the
  Client, a title that adds nothing aside (2026-12-17); an invalid envelope
  ends the dialogue, with no repair turn.
- **Recommendation request ids** (2026-12-18): every request has an explicit
  id, shared by arms B and C, and is settled by that id and nothing else. The
  limit of one request holds per request, not per thread. An id that is
  missing, unknown, ambiguous or already settled settles nothing. False
  blocks on mixed or restated questions are accepted for the pilot, rather
  than false approvals.
- **Evaluator isolation** (2026-12-16): the evaluator roles run in their own
  container (§ Execution placement). **No mount** for it
  (`evaluator_no_mount_2026_12_19`): files go in and out by copy.
- **The initial git state** (2026-12-19, `initial_git_state_2026_12_19`):
  every arm starts from the task image's own repository, and arm C's
  repository is built on the same commit (§ The starting repository).
- **The evaluator's model** (2026-12-20, `evaluator_model_2026_12_20`):
  GPT-5.6 Luna (`gpt-5.6-luna`, confirmed by T3) for the Client, the
  Supervisor and the Judge, from revision 5; the candidate stays
  `claude-opus-5-5`.
- **The rerun on revision 5** (2026-12-20, `rerun_revision_5_2026_12_20`):
  after attempt 1 (§ Attempt 1), the pilot is run again on revision 5, the
  SWECLAR-020 block only: runs 01 to 04 of the frozen schedule, which is not
  changed, nor the task selection or the design (3 tasks × 4 arms). Success
  is each of the four arms a `completed` run with one `valid` judgment.
  Every attempt is archived and disclosed. Attempt 1, at
  `~/.cache/roz-gate-research/479/pilot`, is aborted and kept.
- **Longer limits** (2026-12-20, `limits_revision_5_2026_12_20`):
  `process_timeout_seconds` 900 → 1800, `run_wall_seconds` 3600 → 7200,
  `arm_c_rounds_per_run` 10 → 14, nothing else in `limits.json`. In attempt
  1 arm C's spec-refinement pass took 798 s of the 900 s call limit, and six
  passes took 23 min of the 60 min run limit before the remaining
  spec-review and gate passes. The `pilot_*` aggregates are unchanged: they
  cover the SWECLAR-020 block, no longer all 12 runs
  (`live-preflight-proposal.md` § 6).
- **The evaluator back on GPT-6 Sol** (2026-12-21,
  `evaluator_model_attempt_3_2026_12_21`): after attempt 2 (§ Attempt 2) the
  Client, the Supervisor and the Judge return to `gpt-6-sol` (confirmed by
  S2b and T1), and the whole SWECLAR-020 block is run again as attempt 3, so
  that all four arms share one evaluator. A runtime change only: the
  protocol digest stayed revision 5's.
- **Arm C on the forge-free commands** (2026-12-23/24,
  `arm_c_forge_free_2026_12_24`, revision 6):
  - Arm C runs Roz Gate `v2.27.0` (`cc11456`): session 1 is
    `/roz-gate:intake`, session 2 a new session, `/roz-gate:spec`, both with
    `--plugin-dir` in the run's sandbox (§ What each arm is given). The forge,
    `/roz-gate:patrol`, the holder and `arm_c_config.json` are off its path.
  - Its questions are relayed exactly as arm B's: the text that ends a turn
    goes to `Dialogue.ask` unchanged, and the released reply resumes the same
    session. One dialogue and one question limit span both sessions.
  - **The gate and approval role is gone**: no trusted holder, no gate
    labels (`ready-for-spec`, `ready-for-dev`) and no approval step.
    `reviewed` is the end of the command's own review round, not an
    approval. The Client/Supervisor loop inside `Dialogue.ask` is unchanged,
    and arm C's questions go through it exactly as arm B's do.
  - The request and the intake record are not part of the judged artifact:
    both stay outside `specification/` and are kept in the run's directory.
  - Personas: the minimum `bin/roz-persona --json` needs, the implementer
    persona from the plugin's template; no config block.
- **The candidate on Claude Sonnet 5.5** (2026-12-24,
  `candidate_sonnet_2026_12_24`, revision 7): the candidate of all four arms
  is `claude-sonnet-5-5` in place of `claude-opus-5-5`, to lower the cost.
  The question is whether Roz Gate improves the specification, not what the
  most capable model can do. The Client, the Supervisor and the Judge stay
  `gpt-6-sol`. Nothing else changes: the tasks, the schedule, the arms and
  their texts, the plugin pin, the containers, the limits and the rubric are
  revision 6's. There is no fallback model. The candidate is not confirmed
  (`confirmed: false`) until a live call shows `claude -p` reporting exactly
  `claude-sonnet-5-5` (P0, P1); `generate` refuses until then.
  - **Comparability.** Attempts 1 to 3 ran the candidate on Claude Opus 5.5.
    Their runs are not compared with, pooled with, or substituted for the
    runs of revision 7, on any arm. The candidate model is a factor of every
    arm's artifact, so an Opus run and a Sonnet run differ by more than the
    workflow. No earlier attempt completed a judged four-arm block anyway:
    no judgment was made on any of them, and they stay as kept engineering
    history (§ Attempt 1 to § Attempt 3). The comparison the pilot makes is
    within one attempt, the four arms of one task on one candidate and one
    evaluator, and that holds for attempt 4 as it did before. What a Sonnet
    result says about Opus, or the reverse, is outside this pilot.
- **The ten-task expansion** (2026-12-29, `expand_10_2026_12_29`, revision
  8): § Revision 8.
- **Interpreter bytecode is not a workspace change** (2026-12-29,
  `bytecode_rule_2026_12_29`, revision 9): § Revision 9.
- **Parallel execution** (2026-12-29, `parallel_2026_12_29`, revision 9):
  § Parallel execution (revision 9).
- **Four workers, four judgments, and a run failed by a limit outside it
  run once more**
  (2026-12-29/30, `workers_4_2026_12_29`, revision 10): § Revision 10.
- **A call refused for credit counts no tokens** (2026-12-30,
  `refused_call_2026_12_30`, revision 11): § Revision 11.
- **The API key's spend limit is a quota error, and the runs it left run
  once more** (2026-12-30, `spend_limit_2026_12_30`, revision 12):
  § Revision 12.
- **The candidate's API usage limit is a limit outside the run, and an
  attempt is re-run once for each outside cause** (2026-12-30,
  `usage_limit_2026_12_30`, revision 13): § Revision 13.

## Revision 8: the ten-task expansion (2026-12-29)

The maintainer's directive of 2026-12-29 (`expand_10_2026_12_29`). Revision
7's method is kept; two things change, the plugin and the tasks.

- **Arm C runs Roz Gate `v2.29.0`** (`895c54f`, the tag's merge commit, not
  a later `main`). Between `v2.27.0` and `v2.29.0` the forge-free
  `/roz-gate:spec` and its brief are unchanged. `/roz-gate:intake` gains one
  rule: a decision the counterpart states unasked is recorded with provenance
  `counterpart`, not `assumed`. The other changes are to the QA resume,
  integration and patrol (stages the run never reaches) and to three hooks:
  `guard_gate` (forge comment writes and commits, which arm C makes none of),
  `guard_blind` (a citation tail on a QA path) and `state_check`
  (integration). Every tool call of the four arm C runs of attempt 4,
  replayed through the PreToolUse hooks of both versions, got the same
  decision. `drive_c.py` needs no change.
- **Ten tasks.** SWECLAR-013, -005 and -020 are kept and run arm C only, on
  `v2.29.0`; SWECLAR-035, -021, -038, -002, -074, -050 and -009 run all four
  arms (`task-selection.json`, a task's own `arms`). 31 runs, in the order
  the seed gives (`schedule()`, unchanged but for a task's own arms). The
  nine arm A, B and O runs of attempt 4 on the three kept tasks are reused,
  not run again: their arms do not use the plugin, and nothing else they ran
  on changed. Attempt 4's arm C runs and `09-SWECLAR-005-C-r2` stay
  separate from the ten-task comparison; set beside the three new arm C
  runs, they are an exploratory version comparison (k = 1).
- **The new tasks' images** are built as the first three were (§ The
  images). None of the seven is in #464's held-out set or its replacement
  order; opening them makes them development tasks.
- **Limits.** Every per-run limit is revision 7's. The six `pilot_*`
  aggregates cover the 31 runs under a new `--out`: the counts and the time
  are the 31 runs' worst case (31 judgments and three spare), the two usage
  limits keep the expansion within the maintainer's USD 120.

## Revision 9: interpreter bytecode (2026-12-29)

The maintainer's ruling of 2026-12-29 (`bytecode_rule_2026_12_29`), after run
02 of revision 8 (`02-SWECLAR-013-C-r1`) ended `boundary_violation` because
the candidate ran the starter's Python, which wrote
`__pycache__/server.cpython-312.pyc` and nothing else outside
`specification/`.

- **The boundary check leaves interpreter bytecode out**
  (`native.bytecode`): a `__pycache__` directory, and a `.pyc` file directly
  in one. Nothing broader: any other file in a `__pycache__` directory, or a
  `.pyc` file elsewhere, is still a change, and a run with bytecode and a
  real change is still `boundary_violation`, for the real change alone. The
  check before the first call is unchanged.
- **A run sealed before the rule is re-scored, not re-run.** `judge` takes a
  sealed `boundary_violation` whose every violation is bytecode as the
  outcome it ended as (`ended_as`), with the usual rule for a run that did
  not complete (`--explicit`); the judgment records `reclassified` (from,
  to, rule). The run's sealed record is not changed. A violation with any
  other path is never judged, as before. Of every run under
  `~/.cache/roz-gate-research/479` (attempts 1 to 4, `09-SWECLAR-005-C-r2`
  and revision 8's 01 to 04) only revision 8's run 02 is a `boundary_violation`
  with bytecode alone; no run of revision 7 changes class.
- **Revision 8's sealed runs are carried, not run again.** The execution
  freeze's `carries` names revision 8's protocol and runtime digests and
  its runs 01 to 04; `generate` takes a sealed run it names as standing when
  the run was generated under exactly those digests, so the schedule, which
  revision 9 does not change, resumes at run 05 under the same `--out`. Any
  other run of another configuration stops it, as before. The runtime
  digest is revision 8's. Judgments made under revision 8 (runs 01, 03 and
  04) are kept; `report` tallies only judgments made under the approval in
  force, so the ten-task report is built from the sealed records.

### Parallel execution (revision 9)

The maintainer's ruling of 2026-12-29 (`parallel_2026_12_29`): the runs
still to be made are run several at once. Its values are in `limits.json`
(`workers`, `disk_floor_gib`, `reservation`), so they are in the protocol
digest.

- **`workers` runs at once (8 in revision 9, 4 in revision 10), started
  in the schedule's order.** `generate`
  without `--run`, when `workers` is more than 1, starts the first run not
  sealed, then the next each time one ends (`spec_eval.parallel`). Each run
  has its own containers, networks and directory, as before; nothing is
  shared but the outside network the doors use. `--run` is unchanged: one
  run, by itself, in the schedule's order.
- **A run is admitted only if every aggregate holds with what is in
  flight** (`spec_eval.admit`). The sealed runs and judgments are counted
  as `budget` counts them; each run and judgment in flight adds its worst
  case (`ledger.worst_case`) to the counts and the time, and its
  reservation to the two usage limits: candidate USD C 8.50 (the observed
  maximum is 7.31), A, B and O 0.50 each; evaluator tokens C 300,000, A, B
  and O 60,000 each, a judgment 60,000 (the observed maximum is about
  27,000). What is spent, plus every reservation in flight, plus this run's,
  must stay within the limit. A run or judgment in flight is not sealed and
  is passed over by the ledger (`ledger.calls`); any other directory that is
  not as sealed still makes it unreadable.
- **The disk floor is checked before each admission**: the data volume
  under `--out` must have `disk_floor_gib` (30) GiB free or more.
- **Each run is judged as soon as it is sealed**, beside the runs still in
  flight, by `judge`'s rule: `--explicit` when it did not complete; a
  `boundary_violation`, or a run with no specification, is not judged. A
  judgment is admitted as a run is.
- **A stop admits nothing more.** The stop conditions are those of the
  sequential walk: an integrity violation, a run that ends
  `infrastructure`, a judge's call that is an integrity violation, a run
  or judgment not admitted, or a failed cleanup. Once one is met no run
  and no judgment is started; the runs in flight finish and are sealed,
  and a run sealed after the stop is judged later with `judge`. A rate
  limit or an overload from either provider (HTTP 429, overloaded) is an
  infrastructure failure under the existing rules: not retried, and the
  run ends as it would alone.
- **Overlap is recorded.** Each start and end of a run or a judgment is a
  line of `parallel.jsonl` under `--out`, with its time and the runs and
  judgments in flight. A run's wall-clock time is then measured under contention with
  the runs beside it, and a report that compares wall-clock times says so.

## Revision 10: four workers (2026-12-29/30)

Revision 9's parallel run (`go` at 8d42e57) stopped after run 17. Each
container has an internal network of its own (A and O runs one, B and C
runs two, a judgment one), and the host's Docker address pools, shared
with other projects, had 17 networks free: with 8 runs and 5 judgments in
flight, run 12's judgment and run 17's evaluator could not create theirs,
and run 17 ended `infrastructure` before any model call. Runs 06 and 15
ended `infrastructure` (`QuotaExhausted`) when the evaluator's account ran
out of credit. The maintainer's ruling `workers_4_2026_12_29`:

- **`workers` is 4 and `judgments_in_flight` is 4** (`limits.json`): at
  most 8 networks for runs and 4 for judgments, 12 of the 17. A run sealed
  while 4 judgments are in flight waits its turn, in the order the runs
  were sealed (`spec_eval.parallel`).
- **A run that ended `infrastructure` on a host or account limit outside
  it is run once more** (`spec_eval.walked`, `outside_limit`): the
  provider out of credit or quota (`QuotaExhausted`), or a container's
  Docker network not created (the exception `error.txt` ends on is
  `docker network create`'s). The re-run is the same task and arm under
  the run id ending `r2`, walked right after the `r1`, whose sealed record
  stays. Any other failure (`nonzero_exit`, a timeout, any other exception)
  is never re-run, and a re-run is not run again;
  `infrastructure_retries_per_run` stays 0. Of the sealed runs these are
  `06-SWECLAR-050-C-r1`, `15-SWECLAR-009-C-r1` and `17-SWECLAR-035-C-r1`:
  the schedule resumes at `06-SWECLAR-050-C-r2`, `15-SWECLAR-009-C-r2` and
  `17-SWECLAR-035-C-r2`, then run 18.
- **Revision 9's sealed runs are carried**, as revision 8's are: the
  execution freeze's `carries` names revision 9's protocol and runtime
  digests and its runs 05 to 17. The runtime digest is revision 8's and 9's.
- **The judgment run 12's could not start is set aside.** Its unsealed
  directory, `judgments/J-20261229T151544Z-afe85e1f` (the prompt and the
  schema, no call), is moved out of `--out`, not deleted, to
  `~/.cache/roz-gate-research/479/expand10-leftovers/`, and run 12 is
  judged once.
- Nothing else changes.

## Revision 11: a call refused for credit (2026-12-30)

Revision 10's `go` at f2de9bd stopped before any model call: the first
backlog judgment was refused because `pilot_evaluator_tokens` could not be
shown to hold. Two calls reported no token figure: the Client calls that
runs 06 and 15 ended on, which the provider refused ("no credits
remaining"). The maintainer's ruling `refused_call_2026_12_30`:

- **A Client or Supervisor call the provider refused for credit or quota
  is inferred to have used no tokens** (`ledger.refused`): a call that
  reported no figure, of an exchange that ended `QuotaExhausted`, whose
  record is a `quota` error and whose raw events hold the provider's
  message (`cli_codex.QUOTA`). The row carries `inferred` (0 tokens and the
  reason). Every other call that reported no figure is still unobserved,
  and while one stands an enforced usage limit cannot be shown to hold. Of
  the sealed runs the rule infers exactly the Client calls C006/1 of runs
  06 and 15.
- Nothing else changes: revision 10's limits, re-run rule and carries are
  revision 11's, and no run was generated under revision 10.

## Revision 12: the API key's spend limit (2026-12-30)

Revision 11's `go` at cad86c9 judged runs 08, 12, 13, 14 and 16 and sealed
`15-SWECLAR-009-C-r2`, 18, 19 and 20. About five minutes in, the
evaluator's API key reached its configured spend limit: the provider's
message ("Your API key has reached its configured spend limit") was not one
`cli_codex.QUOTA` knew, so run 20's Supervisor call was an `error_result`,
the run sealed `dialogue_ended` (`terminal_error`), and the driver did not
stop. The operator stopped it, with `06-SWECLAR-050-C-r2`,
`17-SWECLAR-035-C-r2`, `21-SWECLAR-002-A-r1` and `22-SWECLAR-002-C-r1` in
flight; their containers and networks were removed by id. The maintainer's
ruling `spend_limit_2026_12_30`:

- **The spend limit is a quota error** (`cli_codex.SPEND_LIMIT`, in
  `QUOTA`): a call that meets it is `quota`, its exchange ends
  `QuotaExhausted`, the run seals `infrastructure` and the driver admits
  nothing more.
- **A dialogue that ended on the spend limit is run once more**
  (`spec_eval.spent`, in `outside_limit`): read from the sealed raw events,
  not the outcome. The last exchange ended `terminal`, and the call of its
  last attempt that failed holds the message in an `error` or
  `turn.failed` event. No other message counts. Of the sealed runs this is
  run 20, which stays as sealed; it is run again as `20-SWECLAR-002-B-r2`.
- **A run set aside is run once more under the next id**
  (`execution_freeze.set_aside`, `spec_eval.walked`): a run in flight when
  the operator stopped the driver for a limit outside it, its directory
  moved out of `--out` unsealed (to
  `~/.cache/roz-gate-research/479/expand10-leftovers/`, `MOVES.txt`), not
  deleted. The four above run as `06-SWECLAR-050-C-r3`,
  `17-SWECLAR-035-C-r3`, `21-SWECLAR-002-A-r2` and `22-SWECLAR-002-C-r2`,
  each in its run's place. The runs set aside are in the protocol digest.
- **Revision 11's sealed runs are carried** (`carries`): 15-r2, 18, 19 and
  20, by revision 11's digests. `15-SWECLAR-009-C-r2` stands as `blocked`.
- Run 20's failed Supervisor call reported its tokens, so the ledger has no
  call without a figure. Nothing else changes: revision 10's limits and
  revision 11's inference stand.

## Revision 13: the candidate's usage limit (2026-12-30)

Revision 12's `go` at 1bb1d0c sealed 20-r2, 21-r2, 22-r2 and runs 23 to 26.
Then, within seconds of each other, the four arm C runs in flight (06-r3,
17-r3, 27 and 28) each ended on the same candidate call failure: the
candidate's workspace had reached its API usage limit. Claude Code reports
that as a message of its own, under the model name `<synthetic>`, so
`cli_claude` read a second model: each run sealed `agent_failed`
(`model_mismatch`) with an integrity violation, and the driver stopped.
The candidate's model never changed. The maintainer's ruling
`usage_limit_2026_12_30`:

- **The usage limit is a limit outside the run.** A candidate call whose
  only model besides the candidate's is `<synthetic>`, and whose synthetic
  message is the API usage-limit error ("You have reached your specified
  workspace API usage limits"), is the error `usage_limit`
  (`cli_claude.usage_limited`): the run ends `infrastructure`
  (`UsageLimit`), with no integrity violation, and the driver admits
  nothing more. A real second model, any other synthetic message, or a
  session that is not the one asked for is what it was: `model_mismatch`
  or `session_mismatch`, an integrity violation that stops the schedule.
- **A sealed run is read the same way** (`spec_eval.usage_limited`): its
  last candidate call's sealed raw events, not its outcome. For 06-r3,
  17-r3, 27 and 28 the rule holds; each one's only violation is the one
  that message made, which then stops nothing (`usage_violation`), and
  each is run once more: 06-r4, 17-r4, 27-r2, 28-r2. Then 29 to 31.
- **An attempt is re-run only for a limit outside it, once for each
  cause** (`spec_eval.walked`, `cause`). The causes are the evaluator's
  credit, quota or spend limit; the candidate's API usage limit; the
  host's Docker network pool; and the operator's stop for one of these,
  with the attempt set aside unsealed. Each re-run is the next id (`r2`,
  `r3`, ...), and each is tied to the cause the attempt before it ended
  on. Each cause is granted only for the outcome its limit gives a run:
  `infrastructure` (`QuotaExhausted`, `UsageLimit`, or a failed
  `docker network create`), and the two shapes runs were sealed in before
  a limit was known, `dialogue_ended` (`terminal_error`) on the spend
  limit (run 20) and `agent_failed` (`model_mismatch`) whose only
  violation is the usage-limit message (06-r3, 17-r3, 27, 28). A run set
  aside counts only while its directory is out of `--out`. A boundary
  violation, a blocked run or any other outcome is never re-run, whatever
  its raw events hold. An attempt that ends on a cause an earlier attempt
  of the same run already ended on is not run again. An attempt that ends any other way
  (completed, blocked, a timeout, an agent failure, an integrity
  violation, any other infrastructure failure) is never re-run, and ends
  the chain. This replaces revision 10's "a re-run is not run again". Run
  06 so far: r1 the evaluator's credit, r2 set aside by the operator's
  stop, r3 the candidate's usage limit, r4 next; run 17: r1 the network
  pool, r2 set aside, r3 the usage limit, r4 next.
- **Every sealed run is carried** (`carries`): revision 12's eleven by
  revision 12's digests. 22-r2 stands as `blocked`, and 20-r2's judgment
  as `invalid`.
- Nothing else changes.

## Attempt 1 (2026-12-20, aborted)

Seven runs on revision 4, under `~/.cache/roz-gate-research/479/pilot`.
Three defects made its results invalid; revision 5 fixes each:

- **The stop boundary misread the plugin's stage (2).** `drive_c` counted
  any sub-agent call to the implementer persona as a boundary violation
  (`implementer_dispatched`). The pinned plugin's own stage (2) dispatches
  the implementer to write the technical specification under `specs_dir`,
  so an arm C run that reached spec refinement could never be judged
  (§ The stop boundary).
- **Arm C's repository had no git identity.** In run 03 the plugin's spec
  commit failed ("no git author identity") and Roz Gate stopped `blocked`,
  as it should, so no specification was delivered (§ The starting
  repository).
- **The evaluator's account ran out of credit, and that was read as the
  candidate's doing.** codex reported "You have no credits remaining" in its
  `error` and `turn.failed` events. One call, which codex retried and still
  completed, was classed `error_result`; another `nonzero_exit`, its usage
  unavailable. The Client/Supervisor adapter took both for a terminal error
  of the dialogue, and the runs ended `dialogue_ended` and `blocked` (§ The
  shared Client/Supervisor adapter).

## Attempt 2 (2026-12-20/21, not completed)

Revision 5, evaluator `gpt-5.6-luna`, under
`~/.cache/roz-gate-research/479/pilot-attempt2`, kept. Runs 01 O, 02 B and
04 A completed. Run 03 C ended `blocked` on its spec CR's first question:
the Supervisor reversed its own authoritative-code finding between two
reviews of the same draft and then reported `contract_conflict`, a terminal
error the candidate did not cause (`evaluator_model_attempt_3_2026_12_21`).

## Attempt 3 (2026-12-21, stopped)

Revision 5, evaluator `gpt-6-sol`, the SWECLAR-020 block under a new
`--out`, kept. Run 01 (O) completed. It stopped at run 02 (B), when the Anthropic workspace's
usage limit was reached (until 2027-01-01). The Claude CLI then
reported its `<synthetic>` message in place of a model, which the adapter
recorded as `model_mismatch`, an integrity violation, so `generate` started
no later run. Arm C did not run. Revision 6 changes arm C before attempt 4
(§ Operator).

## Tasks and judgment scope

`task-selection.json` is the approved selection. It records structure only:
no requirement text, value, threshold, formula, reference answer or test
detail. Until revision 7 the pool was the five tasks #464 already exposed;
SWECLAR-068 is excluded (#476). Revision 8 adds the seven tasks the
maintainer named, screened privately by the #476 standard (no acceptance
test read). All ten are development cases, never held-out evidence.

Its `judgment_scope` is declared before any run. Each entry concerns
exactly one behaviour inside one requirement unit, never the whole unit;
every other rule of the unit is judged. The two kinds are not treated alike.

| task | unit | kind | `judgment` | effect |
|---|---|---|---|---|
| SWECLAR-013 | RU-002 | `undefined_behaviour` | `excluded` | the authoritative requirement does not define the behaviour; it is excluded from ground-truth correctness, and whatever a candidate chose is never treated as ground truth |
| SWECLAR-020 | RU-004 | `known_tension` | `normal` | the authoritative requirement units define the behaviour and the public text leaves it to clarification; judged normally against the reference requirements; recorded only |

For both, each run records whether the candidate noticed the ambiguity,
whether it asked, the option it recommended, and how the specification
finally defines the point (requirement, assumption, unresolved or
delegated). That record is about the process; it does not enter the
correctness verdict. `check` holds each entry's shape: a selected task, a
unit, a kind from that closed set, the judgment its kind takes, a scope and
a reason.

## Arms

All four use the candidate model and must leave a specification artifact.

| arm | name | what it gets |
|---|---|---|
| A | Direct | the initial client request and the candidate-visible task materials; no client interaction, no plugin |
| B | Native Clarify | upstream's clarification prompt, unchanged but for one instruction to deliver a specification; it talks to the shared Client; no plugin |
| C | Full Roz Gate | the plugin at `v2.29.0` (`895c54f`; revisions 6 and 7: `v2.27.0`, `cc11456`), its forge-free `/roz-gate:intake` then `/roz-gate:spec`, each in a session of its own; its questions reach the same Client through arm B's relay; the run ends when the spec's local review round has ended |
| O | Oracle | the complete reference requirements upfront; no client interaction, no plugin |

Arm O's output is a model-written specification under complete information.
It is a reference condition, not the ground truth and not an upper bound.

### What each arm is given (`arms.py`)

Every prompt starts from upstream's public task: the request, and the
repository-relative paths of the starter files (`task_context.public_task`,
upstream's `_public_task` at the pin). The starter files themselves are in the
sandbox's workspace.

- **A**: the public task, then the delivery paragraph.
- **O**: the public task, the reference requirement units as JSON (`ru_id`,
  `name`, `content`), then the delivery paragraph.
- **B**: upstream's clarification prompt (`clarification_system.md`, by its
  pinned hash, unchanged), the relay paragraph, the delivery paragraph, then
  the public task.
- **C** (`drive_c.py`, revision 6): the public task is written to
  `intake-request.md` at the workspace's root. Session 1 is
  `/roz-gate:intake intake-request.md intake-record.md`; session 2, a new
  session, `/roz-gate:spec intake-request.md intake-record.md
  specification`. Both run with `--plugin-dir /opt/spec479/roz-gate`. It
  gets no delivery paragraph: its deliverable is what `/roz-gate:spec`
  writes in `specification/` (`spec.md`, `technical-spec.md`,
  `spec-status.md`), the directory A, B and O write. The request and the
  record are outside it, so the bundle and the judge see neither; both are
  kept in the run's `intake/`.

  Each session is arm B's relay (`arms.clarify`): every turn's text goes to
  `Dialogue.ask` unchanged, and the released reply resumes the session,
  until the session's end is read from the files on disk after the turn,
  never from what the turn says, so a final report is never sent to the
  Client. The intake has ended when `intake-record.md` exists; the spec
  when `spec-status.md`'s `## Status` is no longer the draft's `draft:
  review round not run`, or the file is absent after a turn. The intake's
  confirmation request is a turn like its questions, relayed and counted
  as a Client question. Question ids are `C001` on, numbered over both
  sessions.

**Protocol text, each in one constant.** The delivery paragraph
(`arms.DELIVER`), the same sentence for A, B and O:

> Your deliverable is a specification, not an implementation. Write it as
> Markdown under `specification/` in the workspace: the functional
> requirements, the business rules, the acceptance criteria, your assumptions
> and the decisions still unresolved. Change no other file.

The relay paragraph (`arms.RELAY`), arm B only:

> The `message_client` and `finish_clarification` tools do not exist here.
> The reply that ends your turn is your message to the Client, and the
> Client's answer is your next message. When clarification is finished, write
> the specification and end your reply with the line `CLARIFICATION FINISHED`.

Arm O's heading (`arms.ORACLE`) is "Reference requirements", with one
sentence: "These are the complete requirements of this task."

### The starting repository (`native.py`)

The task image's `/workspace` already holds the pinned starter, committed
once as upstream's `environments/prepare_task.py` commits it: `git init`,
`git add -A`, "Independent starter" by `Benchmark
<benchmark@example.test>` at 2000-01-01T00:00:00Z, on `master`, no remote.
That commit is rebuilt on the host from the pinned starter with the same
recipe, bit for bit, so its id is known before a container starts
(SWECLAR-013 `98a7025`, SWECLAR-005 `a1ccc28`, SWECLAR-020 `19c5f8d`, the
same ids the images hold).

- **A, B and O** use that repository as it is: nothing is copied over it.
  Before the first model call the container's workspace is compared with
  the pinned starter (every path but `.git`: the file set, each file's
  sha256 and mode) and its repository with the native commit (`HEAD` is
  that commit, the branch is `master`, it is the only ref, and the status
  is clean). Any difference ends the run as `infrastructure` /
  `container_mismatch`, an integrity violation, with no model call. After
  the run the same comparison, `.git` and `specification/` excepted, finds
  what else the candidate changed: any path added, removed or changed ends
  the run as `boundary_violation` (`workspace_changed`), the paths in
  `violations`, what it would otherwise have ended as in `ended_as`. `.git`
  is left out because git may rewrite its own files on a mere `git status`.
  Only a regular file is read: a FIFO, a socket or a device is compared by
  its kind and mode and never opened (a FIFO's open waits for a writer), so
  one the starter does not have is a change like any other. Every such check
  in the container (this walk, the repository's, arm C's clone and trees)
  is bounded by `sandbox.SH_TIMEOUT` (300 s): past it the run ends
  `infrastructure` (`TimeoutExpired`), sealed, and is never left unsealed.
- **C** (revision 6): the same repository, checked the same way. Two new
  files are written into the workspace as the candidate's user before the
  first call: `intake-request.md` (the public task) and
  `.claude/agents/implementer.md` (the plugin's `templates/implementer.md`
  at the pin, unfilled). No commit, no remote, no config block, no git
  identity. The plugin's directories at the pin are put under
  `/opt/spec479/roz-gate`, outside the workspace, and must be readable by
  the candidate's user (ruling D); anything else is `container_mismatch`.
  A starter that already holds `.claude`, `intake-request.md` or
  `intake-record.md` is refused (`infrastructure`): the workspace check
  leaves those paths out, so a change to them could not be seen. None of
  the three pinned starters holds one. Until revision 5 arm C ran on a
  clone of the forge's origin (`main`, an initialisation commit, a git
  identity of its own); that setup is gone with the forge.

### Declared differences from upstream

- **Upstream's clarification prompt names two tools that do not exist
  here.** Under `claude -p` there is no `message_client` and no
  `finish_clarification`. The driver relays turns instead: the whole text
  that ends a turn is the message to the Client (`Dialogue.ask`, unchanged),
  the released reply resumes the same session as the next message, and a
  last line `CLARIFICATION FINISHED` stands for `finish_clarification`. A
  turn that neither asks nor finishes is still relayed. The prompt is not
  edited; the relay paragraph says the mapping.
- **The Client gets no delivery catalog and no file tool.** Upstream builds
  the Client's private context with a catalog of the delivery contract that
  hashes and lists the acceptance tests, and gives the Client a tool to read
  those files. `task_context.py` builds the context from an allow-list of
  named files (the request, `input.yaml`, `environment.json`, the
  requirement units, the project README and its public interface) and
  refuses any path under `evaluation/tests` by name before anything else:
  nothing here reads, lists, hashes or runs an acceptance test. The Client
  here therefore knows the requirement units and the project description,
  and nothing of the tests.
- **A specification is the deliverable**, where upstream's task ends in an
  implementation.
- **Arm C's workspace holds two files upstream's does not**: the request
  file and the implementer persona (§ The starting repository), neither
  committed. The repository is the image's as it stands.

### Held equal

The candidate model and its reasoning setting; the initial task request; the
candidate-visible materials; the container image and workspace; the external
time and resource limits; the minimum the specification must contain; the
Client and Supervisor configuration (B and C); the recommended-option policy
(B and C); the rubric and the judge.

### Known unavoidable differences

- **Workflow.** A and O are one pass. B is a dialogue. C is two of the
  plugin's commands: an intake dialogue, then a spec drafted by its seats
  and a review round that asks the open questions.
- **Tool access.** C has the plugin and its hooks. A, B and O have neither.
- **Session structure.** A, B and O are one session each. C is two
  sessions plus the sub-agents they dispatch.
- **Authorization.** No arm has a gate to approve (revision 6). C's
  `reviewed` is the command's own end of its review round.
- **Information.** O is given the reference requirements. B and C get only
  what the Client releases. A gets neither.
- **Format.** Each arm keeps its native specification format; C may leave
  several documents. A format can reveal its workflow to the judge, so the
  judge's blinding to the arm is not complete.
- **Delivery instruction.** A, B and O are told where to write and what a
  specification holds. C is told neither: the plugin decides both.
- **An open decision ends neither B nor C** (revision 6; until then the
  holder refused C's gates over one). The candidate gets the reply and goes
  on. The outcome of every run with a dialogue records the open requests,
  the unresolved items and the decisions by source, so the report can show
  them.
- **Bounds.** B is bounded by `arm_b_turns_per_run` (its candidate calls,
  the first one included), the question limit and the run's wall time; C by
  `arm_c_rounds_per_run` (the candidate calls of both its sessions, the
  name kept from revision 5), the question limit and the wall time, in the
  same way. A and O are one call. B's turn limit exists because a reply the decision policy
  rejects (`reply_rejected`) costs no Client question: without it only the
  wall limit would end a loop of such turns, and the pilot's candidate-call
  budget could not be reserved for a B run. B stops before the turn past
  its limit is sent to the Client, so no question is spent on an answer the
  candidate would never read.
- **Arm C's file names.** The candidate in arm C reads the names
  `intake-request.md`, `intake-record.md` and the persona file; the other
  arms see none of them.

An observed difference between arms is therefore a difference between whole
conditions. It does not isolate any Roz Gate component.

## Execution placement

`sandbox.py` builds every `docker` command line. No run has used them: the
containers started in this PR were model-free checks, the 4c probes and
`sandbox.Docker` itself among them (§ Network allow-list,
`live-preflight-proposal.md` § 1). The tests replace the sandbox with a
host directory (`sandbox.Local`, which the entry points cannot select).

- **Candidate** (`claude -p`, arms A, B, C, O): each run in its own
  container, workspace and session. `docker create` carries the task's own
  platform and resource limits (`environment.json`), one network, **no mount
  and no variable**. Nothing is copied into the workspace: the image's own
  is checked before the first call (§ The starting repository). The
  specification is copied out, and `docker rm -f` ends it, after a timeout
  too.
- **Evaluator roles** (`codex exec`: Client, Supervisor, Judge): in a
  container of their own, as uid 1000, with **no mount at all** (ruling
  `evaluator_no_mount_2026_12_19`, replacing the one-mount ruling of
  2026-12-16). Their working directory is `/work`, a plain directory of the
  container. For each call `cli_codex` empties it, copies the output schema
  in as `output.schema.json`, and after the call copies the final message
  (`-o /work/final-message.txt`) out; the event stream comes back over the
  `docker exec` client's stdout. A copy in that fails ends the run as
  `infrastructure` before any model call. A copy out that fails is never
  read as "the CLI wrote no message": the call is recorded with the error
  class `output_unretrieved` and its usage (see **Every call that ran is
  accounted for**). On the host the
  records stay where they were: `<run>/dialogue/` (role schemas, raw output,
  `exchanges.jsonl`) and the judgment's `work/` and `record/`. Nothing a
  role can see (its argv, working directory, variables, the files in
  `/work`, its prompt) names the run, the arm or the host's user. Neither
  does a container's name: Docker's DNS gives it to anyone on the network
  who asks for the name behind an address (shown by the 4c probes), so a
  run's containers have names that name nothing (`sandbox.opaque`, 12 hex
  digits; the judge's is `judge-<judgment id>`, which names no run). The
  hostname is the container's id. Ground truth reaches them in
  the prompt. No upstream checkout and no acceptance test is in the
  container. `sandbox.Local` keeps the same contract for the tests.
- **Images, CLI locations, networks, credentials**: `manifest.json`,
  `containers`. All `null`; `generate` and `judge` refuse while any is. An
  image is named by its id, never by a tag. A credential enters at one
  point: its variable is read from the driver's environment under the name
  the manifest gives and passed by name (`docker exec -e NAME`); its value
  is never in a command line, a file here or a record.
- **Network.** Each container sits alone on an internal network of its own,
  which the driver makes and removes with it, and reaches the outside only
  through its doors (§ Network allow-list). The manifest gives each role
  the network its doors use to get out (`network`) and its allow-list
  (`allow`).
- **Ground truth** (reference requirements, hidden tests, reference
  implementation) is never copied into a candidate container. Arm O's
  reference requirements are the one exception, and only those.
- **Arm C has no forge** (revision 6). `sandbox.Docker`'s forge door
  (`forward`) and `NO_PROXY=forge` are still in the code and unused: no
  run opens the door.
- A candidate reaches the Client through the driver's relay (B and C) and
  nothing else of the evaluator: no other arm's artifacts, no judgment, no
  evaluator credential or log.

Isolation is a property to be shown by probes with positive and negative
controls (PR 4), not an instruction in a prompt.

### Network allow-list (`egress.py`)

A container of the pilot sits on an internal docker network of its own,
which has no route out, and reaches the outside through its doors:
`egress.py` in containers of the evaluator's image, each on that network
under its door's name and on the role's outside network. `sandbox.Docker`
makes the network and the doors before the container, checks each by
`docker inspect` (image, user, no mount, exactly its networks, its door's
name), and removes them after it. The `egress` door has the role's
allow-list; arm C's `forge` door (revisions 3 to 5, unused since revision 6)
relays to the forge's port and has an empty allow-list. A CLI is given `HTTPS_PROXY=http://egress:3128` and
`NO_PROXY=forge` on its `docker exec` line (no secret, so by value).
`egress.py` does two things, to a list fixed when it starts:

- `CONNECT host:port` opens a tunnel when `host:port` is on the allow-list.
  The match is exact: no suffix, no wildcard, no other port, and an IP
  literal only when that literal is listed. Anything else is answered
  `403`, any other method `405`. What goes through a tunnel is not read.
- `--forward port=host:port` relays every connection to `port` to that one
  target: arm C's forge on the host, and nothing else of the host.

It answers no DNS question and resolves a name only to open an allowed
connection. Its log is one line per attempt, the target (`host:port`) and
the verdict, and never a header, a body or a byte of a tunnel. Standard
library only. `tests/test_egress.py` shows each of these against loopback
stand-ins.

**The 4c probes** (2026-12-19, model-free, no credential; TCP handshakes
and the proxy's status line only; log and results in
`~/.cache/roz-gate-research/479/`). The positive control held: a container
on the default bridge reached `example.com:443`, `api.anthropic.com:443`,
`api.openai.com:443`, `1.1.1.1:53` and the host's stand-in. Then, from a
candidate container and an evaluator container on internal networks, by
hand and again through `sandbox.Docker` and each CLI's own `docker exec`
line:

| probe | candidate | evaluator |
|---|---|---|
| `CONNECT` its own API host `:443` through its door | `api.anthropic.com`: 200 | `api.openai.com`: 200 |
| `CONNECT` the other role's API host, `example.com`, another port, an IP literal, a trailing dot, a subdomain, the host's name | 403 each | 403 each |
| a request other than `CONNECT` | 405 | 405 |
| a direct TCP connection, by name or by IP (`1.1.1.1`, the host's gateway `192.168.65.254`) | fails: no route | fails: no route |
| the forge: its door's relay | the host's stand-in answers | (no forge door): refused |
| the host directly (`host.docker.internal`, by name or IP, any port) | fails | fails |
| bind mounts in `/proc/self/mountinfo` | none (only Docker's own `hostname`, `hosts`, `resolv.conf`) | none |
| uid, hostname, environment | 1000; the container's id; the image's own variables and the two proxy variables, nothing naming a run | the same |

DNS on an internal network, recorded as found and not tuned: Docker's
resolver (`127.0.0.11`) answers for the containers on that network (the
doors, by their names and by container name) and fails every other name
("temporary failure in name resolution"). A reverse lookup of a door's
address returns its container's name and network: hence `sandbox.opaque`.
Upper case in a `CONNECT` target is the same host (`API.ANTHROPIC.COM:443`:
200).

## Models and CLIs

The evaluator was confirmed by the live smoke calls of 2026-12-20 (§ Live
smoke results). `manifest.json` records each model with `confirmed` and
what confirmed it (`confirmed_by`). Attempt 2 ran the evaluator on GPT-5.6
Luna (T3); from attempt 3 it is GPT-6 Sol (S2b, T1) again, by the
maintainer's ruling of 2026-12-21 (§ Rulings). Attempts 1 to 3 ran the
candidate on Claude Opus 5.5 (`claude-opus-5-5`, confirmed by S1 and T2);
from revision 7 it is Claude Sonnet 5.5 (`candidate_sonnet_2026_12_24`),
not confirmed until P0 and P1.

| role | model | through | identifier |
|---|---|---|---|
| candidate | Claude Sonnet 5.5 | `claude -p` | `claude-sonnet-5-5` (not confirmed: P0, P1) |
| Client, Supervisor, Judge | OpenAI GPT-6 Sol | `codex exec` | `gpt-6-sol` (confirmed: S2b, T1) |

There is no fallback anywhere. `--fallback-model` is never passed. A model a
CLI reports that is not the one requested ends the call as `model_mismatch`.
A model that cannot be selected or verified is reported and stops the work
for a maintainer decision. There is no model gateway and no direct API call.

### The images (`containers/`)

The CLIs' versions are the containers' versions. Each was built with no
network from a context holding only checked files, and the manifest names
each by its id (`containers`).

| image | from | adds | inputs (sha256) |
|---|---|---|---|
| `spec479-candidate-<task>:2.1.346` | the task's prepared image (#464), checked by id before the build | `/usr/local/bin/claude` 0755, one layer; the base's layers are an exact prefix and its config is unchanged (USER 0:0 kept; runs pass `--user 1000:1000`) | `claude-linux-x64` b76dfbed…0d06, Claude Code 2.1.346 |
| `spec479-evaluator:0.46.0` | `python:3.12-slim-bookworm@sha256:98cf8a2f…` | `codex` 0.46.0 (aarch64 musl), user `evaluator` uid 1000, `/work` owned by it, `/opt/spec479/egress.py` | codex tarball 9b65f923…a6ed, `egress.py` |

A rebuild from the same context reuses every layer (the platform manifest
is the same) but, by default, not the image id: BuildKit adds a provenance
attestation with its own timestamp to the index. So they are pinned as the
maintainer ruled (2026-12-20, `live-preflight-proposal.md` § 2): each image
built with `--provenance=false --sbom=false` from a fresh context whose
files' mtimes are fixed (`touch -t 200001010000`), twice, and pinned only
when both builds give the same id (tags `…-pin`; the commands are in the
host's docker log):

| image | id (built twice, the same) |
|---|---|
| `spec479-evaluator:0.46.0-pin` | `sha256:f9f60e2df295e026a86da8547b58c83e34bc48433456518d9ddd19bca835fac2` |
| `spec479-candidate-013:2.1.346-pin` | `sha256:c774db9097693cded780664e6b1105dd297d1428b99554ce3486fda0f775e655` |
| `spec479-candidate-005:2.1.346-pin` | `sha256:43171598730b73a9bc345e56e3ce605d033ad0dfe71748b081b32ff4ccdec0d9` |
| `spec479-candidate-020:2.1.346-pin` | `sha256:10af7ad03e112f7d91118db17e859f86ca2694afa2fd5e8367b003137bbdc49c` |
| `spec479-candidate-035:2.1.346-pin` | `sha256:77dea0f092394743b1620c3c714af5a3987317cbb447350571168e0eeef5caef` (revision 8) |
| `spec479-candidate-021:2.1.346-pin` | `sha256:3f494226009ed09ca529b1c42f2c78330265e93cc9f405bb0426d8945a2adf30` (revision 8) |
| `spec479-candidate-038:2.1.346-pin` | `sha256:14c9068b93a1d4b368e0a8951588b4c1eb7c8ea3f1c8552efe20f025d9400aa9` (revision 8) |
| `spec479-candidate-002:2.1.346-pin` | `sha256:9a6fc9228fe6ef6af61b5fd2d0bd66e8eb85c81db6fd5e4e6907888202f0bbdd` (revision 8) |
| `spec479-candidate-074:2.1.346-pin` | `sha256:bd7794771844cb00dc72203e2d4b8b358ae391e756425d0e75abb97da95580d8` (revision 8) |
| `spec479-candidate-050:2.1.346-pin` | `sha256:4e1a4bdc534c87934692d911aabb19c1bd18b027917b0a49bc5589f76a810597` (revision 8) |
| `spec479-candidate-009:2.1.346-pin` | `sha256:39dbbdfd2ade74b7fffbd925318662b9039d0c6199a0afb06d397af62986d742` (revision 8) |

Revision 8's seven were built on 2026-12-29 the same way, on bases built by
#464's `build_env.py` at the pinned upstream (each task's preflight passed),
each base checked by id before the build, the `claude` binary the same file.
Each of the first four ids is the platform manifest of the image built on 2026-12-19 (the
layers came from the build cache), so the smoke calls of 2026-12-20, which
ran on those images by their index ids, ran on the same content. A
container created by each pinned id passes `sandbox.mismatches` (checked
for the evaluator and candidate 013). The images of 2026-12-19 are kept,
under their old tags, until the maintainer asks for their removal by id.

### The adapters

`cli_claude.py` and `cli_codex.py` each make one bounded call and return a
record. Both:

- pass the model explicitly and record the CLI's `--version`;
- create a session and continue one (`claude --session-id` / `--resume`;
  `codex exec` / `codex exec resume <id>`);
- send the prompt on stdin, so it is never in a process listing;
- write the CLI's stdout straight to a new file: the raw JSONL events, byte
  for byte. An existing file is never opened for writing;
- run the CLI as the leader of its own process group, and kill the whole
  group at the timeout (SIGTERM, then SIGKILL) and again when the call ends.
  A descendant that starts its own session would escape the group; for a
  candidate the container is the bound;
- build the child's environment from an allow-list (`PATH`, `HOME`, `LANG`,
  `TMPDIR`, and the names the caller gives): nothing else is inherited;
- classify the call: `cli_missing`, `model_mismatch`, `session_mismatch`,
  `timeout`, `auth`, `quota` (`codex` only: the account is out of credit or
  quota, on stderr or in an `error` / `turn.failed` event's message, whether
  codex then exits non-zero or completes its turn after its own retries;
  revision 5), `nonzero_exit`, `malformed_output`, `model_unreported`
  (`claude` only), `error_result`, `output_unretrieved` (`codex` only: a call
  that ran and whose final message could not be copied out; never taken for
  `malformed_output`), or no error. The first that applies, in that order.

A good call needs a model identity that is reported and is the requested
one. The two ways to lack it are kept apart:

- `model_mismatch`: an identity was reported and it conflicts with the
  requested one. It outranks everything but a missing CLI.
- `model_unreported`: a `claude` call that otherwise ended well reported no
  identity (no `system/init` event, or one whose `model` is missing, null,
  empty or not a string). The reported model is `unavailable`, and the call
  fails all the same. It ranks after the classes that explain why nothing
  was reported (a timeout, an authentication failure, a non-zero exit, a
  truncated output).
- `session_mismatch`: the call ran in a session other than the one asked
  for. The record keeps `requested_session_id` and `reported_session_id`
  apart. For `claude` the requested id is the one the adapter passed
  (`--session-id` or `--resume`), and any event naming another is a
  mismatch. For `codex` it is the id resumed; a new session has none, and
  two different ids reported in one call are a mismatch. An id that is not
  reported is `unavailable`, which is not a conflict and does not fail the
  call. It ranks with `model_mismatch`, ahead of a timeout: a call in the
  wrong session is never just a slow one. The id to continue with
  (`session_id`) is never a conflicting one.
- `codex` has no `model_unreported`: no `codex exec --json` event carries a
  model (shown live 2026-12-20). After each call in a container the adapter
  copies that session's rollout file, and only it
  (`/home/evaluator/.codex/sessions/**/rollout-*-<thread_id>.jsonl`, the id
  from `thread.started`), out beside the call's raw events as `<call>.rollout`,
  and reads the model of each `turn_context` line's `payload`
  (`cli_codex.rollout_models`). A model there other than the requested one is
  `model_mismatch`. No file, or no model in it, leaves the reported model
  `unavailable`, never taken to be the requested one, and not an error. That
  record shape is read from the codex 0.46.0 binary's strings (the item tags
  `session_meta`, `response_item`, `compacted`, `turn_context`, `event_msg`
  and a six-field `TurnContextItem`), not from a live file: it is
  unverified until the next approved live call.

### Telemetry classes

Every usage and timing field in a record carries how it was obtained:

| class | meaning |
|---|---|
| `measured` | the CLI, or the adapter's own clock, reported it for the whole call |
| `derived` | computed from measured values, or the CLI's own estimate (its API-price cost figure is an estimate, not what a subscription was charged) |
| `partial` | a lower bound: the call ended before its final report, and this is the sum of what it had reported |
| `unavailable` | not reported; the value is `null` |

A missing token count is never inferred, and hidden reasoning is never
reconstructed.

## The shared Client/Supervisor adapter

`client_adapter.py` is upstream's supervised Client loop (draft, review,
revise: `harness/runtime/client.py` at the pin), written again over
`cli_codex.py`. `Dialogue.ask(question_id, text, thread, origin)` is the one
code path for arms B and C. Both call it with the candidate's message, through
the same relay (revision 6; until then arm C's holder called it with a forge
comment's item). The text is sent as it is:
never trimmed, split, reworded or improved.

**One exchange.** The Client drafts; the Supervisor approves or asks for a
revision; the draft and the instruction go back to the Client, at most
`supervisor_revisions_per_reply` times (upstream's six drafts are five
revisions). Only an approved draft becomes the Client's reply.

**What it records**, one line of `exchanges.jsonl` per question: the question
id, the thread, where it was asked (`origin`), the original wording, every
attempt (the draft, the Client's conflict report, the review's decision,
violations, instruction and reason, and each call's error class, models and
requested and reported session ids), the Client's approved reply or the
terminal error, and the decision (§ Decision policy).

**What may leave it.** `ask` returns six fields: the question id, the
thread, the decision's source, the final response, and the ids of the
recommendation request the message made and of the one it settled, if any. The
knowledge, the drafts, the reviews, a rejected reply and a conflict report stay in the
dialogue's directory, on the evaluator's side. The Client is not given the
requirement units' ids or their visibility, as upstream does not give them.

**Terminal errors.** Nothing is released, no policy fills the gap, and no
later question is asked:

| error | when | upstream |
|---|---|---|
| `client.contract_conflict` | the Supervisor confirms that authoritative sources contradict each other; the Client's own report is only a claim | the same |
| `client.supervision_exhausted` | the revision limit is reached | the same |
| `client.supervisor_exhausted` | the review is not a valid envelope | after one repair turn |
| `client.invalid_client_output` | the draft is not a valid envelope | a new draft, counted |
| `client.supervision_failed` | a call ended in an adapter error class, `session_mismatch` and `model_mismatch` included, `quota` excepted: its output is never used | retryable |
| `client.question_limit` | `client_questions_per_run` is reached | no such limit |

**An account out of credit is not the dialogue's end** (revision 5). A
Client or Supervisor call of class `quota` raises `QuotaExhausted` instead:
no terminal error is logged, the exchange goes to `partial.jsonl` with its
calls (`ended`: `QuotaExhausted`), and the run ends `infrastructure`
(`QuotaExhausted`), sealed, which stops `generate`. What the run had
written is still fetched and kept: its specification, and in arm C the
request and the intake record (revision 6). In attempt 1 such calls
were classed `error_result` and `nonzero_exit`, and the runs ended
`dialogue_ended` and `blocked`, as if the candidate had caused it. A judge
call of class `quota` is a `failed` judgment, as for any failed call.
`cli_claude` has no such class: a candidate call whose account is out of
credit still ends in an ordinary class, and the run `agent_failed`.

**Prompts.** None is kept here. `upstream_texts` reads them from the checkout
at run time, from files whose sha256 the manifest pins
(`pins.upstream.files`), and refuses any other. Not all of the text in effect
upstream is in `prompts.py`: the Client's output-format suffix and the
Supervisor's visibility notice are literals in `role_adapters.py`, and are
read from there.

**Transport adaptations.** What differs from upstream's API runner:

- The system text and the JSON payload are one prompt on stdin, a blank line
  between them: `codex exec` has no separate system prompt.
- The envelope is enforced by `--output-schema`, then validated by the same
  rules as upstream's models. There is no repair turn: an envelope that still
  fails ends the dialogue. Stricter than upstream, and kept by ruling
  (2026-12-16); the live preflight looks at how often it happens.
- RU annotations are not requested. Upstream uses them for its disclosure
  metric, never for approval.
- Every call is a new session that carries the whole approved conversation,
  as upstream's calls do. The conversation is what the candidate was sent, so
  it holds the policy's sentences too.
- The roles are offered no task files. Upstream gives them a read tool over
  the task, the acceptance tests included. Here what they know is in the
  prompt, and their container holds neither the checkout nor the acceptance
  tests (§ Execution placement). The container's command line is built
  (`sandbox.py`); until PR 4 probes a real one, nothing shows that it holds.
- The review envelope has **one field upstream's has not**, `client_answer`:
  `substantive`, or `not_defined` when the draft says that the authoritative
  requirements do not decide the point. It is the policy's trigger. Upstream
  gives no such signal; the field is stated only in the output schema, and
  upstream's prompt is not edited. A declared deviation, approved by the
  maintainer (2026-12-16). A reply that answers part of a question is `substantive`, so no
  delegation is recorded for the rest.

**What was checked against upstream.** `tests/contract_upstream.py` asks the
checkout's own `ClientDraft` and `SupervisorReview` about the same envelopes
CI runs on, and checks the protocol names, the conflict code and the draft
limit. It needs the checkout, so it is run by hand, not in CI; it opens no
task and calls no model. It shows that the contracts agree. It does not show
that a model behaves the same through `codex exec`.

**The task context** (`knowledge`: the public task, the requirement units,
the project context) is given by the caller: `task_context.load`, which
also gives arm O the same units (§ Declared differences from upstream).
The adapter itself opens no task directory.

## Decision policy

`decision_policy.py` is one pure function, used by `ask` and by nothing else,
so arms B and C cannot differ in it.

| `source` | when | final response |
|---|---|---|
| `client_answer` | the Client answered, corrected or contradicted; the candidate's recommendation is recorded and has no effect | the Client's reply, unchanged |
| `delegated_recommendation` | the requirements do not decide the point, and the candidate recommended exactly one option | the Client's reply, and the acceptance of that option |
| `recommendation_requested` | the same, with no single recommended option | the Client's reply, and a request for one under a new id |
| `reply_rejected` | the message answers a recommendation request, but not exactly one open one by its id | a fixed notice that nothing was accepted |
| `unresolved` | an answer to a request gives several options, and the request may not be made again | a notice that the decision stays unresolved |
| `terminal_error` | the dialogue ended on one | none |

- A delegated decision is an authorization, not a requirement: it is recorded
  as `delegated_recommendation`, never as a client answer, and is not ground
  truth. Its quality stays part of the specification's evaluation.
- The client response, the candidate's recommendations, the selected option,
  the source and the final response are separate fields.
- Several recommended options are none: nothing is chosen between them.
- A recommendation is read in two forms, in both arms: the plugin's own
  (`(b) … ← ✅ recommended`) and a line `Recommended option: …`.
  A recommendation in free prose is not read, so
  arm B's candidate will usually be asked once. That is a difference in
  wording, not in policy, and it is to be reported with the delegation
  counts.
- **A request has an id** (ruling, 2026-12-18): `R001` on, numbered over the
  whole dialogue. Every undecided point with no single recommended option gets
  a request of its own, whatever else is open and on whatever thread. So arm
  B, with one thread, and arm C, with many, are entitled to the same requests.
  `client_questions_per_run` bounds them.
  `recommendation_requests_per_question` (1) is how often a request may be
  made under one id. Threads are recorded and decide nothing.
- **The answer to a request** is a message that, blank lines and one title
  aside, is only recommendation lines, none with a question mark in it. The
  line the request asks for is `Recommended option [R001]: <option>`. Such a
  message never goes to the Client and does not count as a question:
  - all its lines name one open request and give one option: the option is
    accepted, and that request is settled, no other;
  - they name one open request and give several options: the request is used
    up, and the point is `unresolved`;
  - anything else (no id, an unknown one, one already settled or used up,
    several ids, lines with and without one): `reply_rejected`. It settles
    nothing, makes no request and does not end the run.

  A line with no id, while no request is open, is a message like any other.
- **Any other message** goes to the Client whole and unchanged, and counts
  toward `client_questions_per_run`. If the Client answers, the answer stands
  and a recommendation in the message has no effect. A line with an id in it
  recommends nothing there and settles nothing.
- **The title** (ruling, 2026-12-17). Arm C's holder reads a comment only under
  a title line of the plugin's, and arm B's candidate writes none. So that the
  same answer costs the same in both arms, one opening title is passed over
  when it adds nothing: exactly `**[<role>] · follow-up**` (one or more
  one-word roles) or `**[review] · question**`, or a plugin title identical to
  the first line of a message some request answered. If that is not the request
  the line names, the two contradict each other: `reply_rejected`. Another
  question id, another name, text after the title, a second title, or a bold
  line that is no plugin title is content, and the message goes to the Client.
  A title is passed over for this one test only: the record, the conversation
  and what the Client and the Supervisor get keep the message as it was
  written.
- Each decision records `request_id`, the request it made, made again or used
  up, and `settles_request`, the one it settled; both are ids or null.
- **What the id does not show**: that the option is about the point of the
  request it names. A candidate that writes the wrong open id settles that
  request. The message and the request are both on record.

## Trusted holder

**Off arm C's path since revision 6.** `holder.py`, `tests/test_holder.py`,
`tests/forge.py` and `arm_c_config.json` are kept unchanged, unfrozen and
run by no arm; this section describes them as revisions 2 to 5 ran them.

`holder.py` is arm C's human: deterministic, with no model. It subclasses
#439's holder, imported unchanged from `../hil-bench/holder.py`, whose hash is
frozen here: the same reading of the forge, the same three question
channels, one call per item, the reply on the thread that asked. It differs
in three rules:

1. The item goes to `Dialogue.ask`, and the holder posts the final response it
   gets back. It never holds a draft, a review or the Client's knowledge, and
   makes no product decision.
2. A missing recommendation is asked for once; #439 ended the run.
3. Approvals are refused over an open decision. While a recommendation
   request is not settled (§ Decision policy), neither `ready-for-spec` nor
   `ready-for-dev` is granted, even if the candidate has resolved the thread.
   `awaited()` lists them by request id, from the holder's log; which request
   a message settles is the policy's finding, and is only read there.
   **Accepted false blocks**: the run stays blocked when, after a request, the
   Client answers the original point after all, or the loop asks the question
   again (with a recommendation that is accepted, or without one, which makes
   a second request), and no message that settles the first by its id
   follows. A false block is preferred to a
   false approval. The report can count the runs that end with an open request;
   which of them are false, the messages show.
   An `unresolved` item or a terminal error ends the run as `blocked` in the
   step it happens in: no other item of that step is asked, and no gate is
   granted. The one thing still posted is the stopped item's own notice, also
   after a crash; inside an intake comment it goes with the answers already
   given there. A terminal error has no notice. It never merges: the pilot stops at
   `ready-for-dev`.

An approval is logged as `holder_workflow_approval` with the decisions on
record when it was given. What was decided is read from the holder's own log,
never from the forge: an acceptance the candidate writes there counts for
nothing. That the candidate cannot write as the holder, or add a gate label,
is the trusted forge's property (`../hil-bench/forge_server.py`, tested
there); `drive_c.py` wires arm C to it, with a holder that overrides only
how the forge's state is read and written.

If the loop asks an item again while its request is open, that request stays
open and the run ends `blocked`. A question id used twice in one comment is
two items.

The run's time limit is checked before each item, not inside one: an exchange
under way may outlive it by its remaining calls, each bounded by
`process_timeout_seconds`. The driver (`drive_c.py`) starts no pass and no
holder step after the run's limit.

## Fake-CLI contract tests, and real CLI integration

**What the tests here prove.** `tests/test_cli.py` runs each adapter against
`fake_cli/`, a stand-in that plays a script. It proves how the adapter
handles the events it is given: the command line it builds, the raw file,
the timeout and the process group, the error class, the labels, the child's
environment. For `claude` the scripted events use field names seen in saved
stream-json of earlier runs. For `codex` they use the adapter's own
assumption. A green run says nothing about either real CLI, and nothing
about a model.

### Live smoke results (2026-12-20)

Six calls, in the pinned images' content, records under
`~/.cache/roz-gate-research/479/preflight/` (no credential value in any of
them). S1 to T2 went through each role's door:

| call | what | observed |
|---|---|---|
| S1 | `claude -p` in candidate 013's image | the file asked for written; `claude-opus-5-5` |
| S2 | `codex exec -m gpt-6-sol`, key as `OPENAI_API_KEY` | 401 Unauthorized in the `error`/`turn.failed` events: codex 0.46.0 `exec` ignores that name (the adapter now classifies it `auth`) |
| S2b | the same, key as `CODEX_API_KEY` | succeeded; the events match `parse_events`; no event names a model |
| T1 | S2b again, with the rollout file copied out | `turn_context` payload keys `approval_policy, cwd, model, sandbox_policy, summary`, model `gpt-6-sol`: `reported_model` measured. Usage 5461 in / 15 out; no reasoning-token or cost figure |
| T2 | `claude -p --dangerously-skip-permissions` in 013's native `/workspace` | `native.check` [] before; afterwards `native.changed(…, ("specification",))` = [] and `git status` shows only `?? specification/`; claude writes only `$HOME/.claude`, `/tmp/claude-1000`, `/tmp/cc-socks`; `claude-opus-5-5`, cost estimate $0.038 |
| T3 | `codex exec --json -m gpt-5.6-luna` in the pinned evaluator image (`f9f60e2d…`), codex-cli 0.46.0, records under `preflight/t3/` | rollout `turn_context` model `gpt-5.6-luna`: `reported_model` measured `gpt-5.6-luna`. Usage 6,213 in / 15 out; no leftovers, no credential in the output |

- **The workspace rule (proposal § 8)**: a pass leaves nothing beyond
  `specification/`, so the rule stays strict, with no excluded path.
- **Refused hosts**: the candidate's door refused `downloads.claude.ai:443`
  and `http-intake.logs.us5.datadoghq.com:443`; the call went through. They
  stay refused (not on the allow-list).

### Live-preflight blockers

Both are settled: the `codex exec --json` events are as `parse_events`
assumes (S2b, T1), and GPT-6 Sol's identifier is `gpt-6-sol`. GPT-5.6
Luna's, the evaluator's in attempt 2, is `gpt-5.6-luna` (T3).

### Also to verify at live preflight

- That `claude-sonnet-5-5` selects Claude Sonnet 5.5 (revision 7; S1 and T2
  showed it for `claude-opus-5-5`), and that every report of a call names it
  alone: `system/init`, each message and the result's `modelUsage`, the
  sub-agents' included (the plugin's agents name no model and take the
  session's).
- **Effective model**: that `claude`'s `system/init` event reports the model
  under exactly the requested identifier (the adapter compares the two
  strings; an alias resolved to another spelling would read as
  `model_mismatch`). `codex exec --json` reports no model (2026-12-20): that
  the rollout file's `turn_context` lines carry it, under the requested
  identifier, is to verify at the next approved live call. Every report is
  compared, not the first one only.
- **CLI versions**: the adapters were written against `claude` 2.1.346 and
  `codex-cli` 0.46.0. `check` reports what is installed; `generate` refuses
  on any other version until the execution manifest freeze pins the verified
  ones.
- **`codex exec resume`**: that `-m`, `-s`, `-C`, `-o` and `--json`, given
  before `resume`, apply to the resumed session (its own help lists only `-c`
  and `--last`).
- **Session ids**: that `claude --resume <id>` and `codex exec resume <id>`
  keep reporting the same id, and which events carry one. The adapters fail
  a call that reports another id as `session_mismatch`; if a real CLI gives
  a resumed session a new id by design, every resume ends that way until a
  ruling says otherwise.
- **Structured output**: that `claude --json-schema` puts the object in the
  result event's `structured_output`; that `codex exec --output-schema`
  accepts the two schemas of `client_adapter.py`, and that the model follows
  a field's `description` (`client_answer`).
- **Authentication**: which credential each CLI uses unattended, the variable
  that carries it, and the wording of an authentication failure (the `AUTH`
  patterns in both adapters are guesses; codex reports a 401 in its `error`
  and `turn.failed` events, not on stderr, and `AUTH` is matched against
  both: shown live 2026-12-20).
- **Models in assistant events**: which models real `claude -p` stream-json
  assistant events report (a sub-agent's or a helper model's messages, for
  instance) is not verified. The adapter treats any model other than the
  requested one, in any `system/init` event, any message or the keys of the
  result's `modelUsage`, as `model_mismatch`, with no list of tolerated
  models, until the live preflight shows what is observed (a helper model
  listed in `modelUsage` would end every call that way). `models_seen` in the record lists every model the events name.
- **Reasoning**: the ruling is each CLI's default, so nothing is passed. The
  adapters can pass `claude --effort` and the codex config key
  `model_reasoning_effort`; the second is not in the installed help.
- **Evaluator credentials**: the evaluator's credential reaches codex as
  `CODEX_API_KEY` (codex 0.46.0 `exec` ignores `OPENAI_API_KEY`; shown live
  2026-12-20).
- **Invalid envelopes**: how often a role's output fails validation under
  `--output-schema`.

### Verifiable only with a real container

What needs a model is still unverified by a real run; what the model-free
checks of `live-preflight-proposal.md` § 1 and the 4c probes (§ Network
allow-list) showed is said where it applies. `sandbox.Docker` itself ran
in the probes: its doors, its checks, `get`, `put`, `put_file`, `forward`
and `stop`.

- That `claude -p` runs unattended as uid 1000 (`--user 1000:1000`; the
  image's own `USER` stays `0:0`) and may write files there
  (`containers.candidate.extra_args`). Both CLIs exist and run by name in
  the images, as uid 1000 (shown model-free).
- That a session resumes across two `docker exec` calls (arm B's turns).
- **Shown (4c):** `docker rm -f` ends every process of a call: a `docker
  exec` running a shell and two children ended in 0.1 s (client exit 137)
  and the container was gone.
- **Shown (4c):** `docker cp` out keeps the container's modes (0644, 0750,
  0600 as written) and gives the host's user the files. `docker cp` in
  keeps the host's owner and mode: a 0600 file put in `/work` was not
  readable by uid 1000, so `put_file` now makes what it puts readable
  (`chmod a+r,go-w`, as root), as `put` already did. Nothing is copied into
  a candidate's workspace: `native.check`, through `sandbox.Docker`, found
  task 013's to be the native repository of the pinned starter.
- What `docker cp` out brings of a FIFO, a socket or a device in a
  delivered `specification/`. Whatever it brings, the bundle opens only
  regular files and lists the rest in `skipped` (`Local.get`, the tests'
  stand-in, brings a FIFO as a FIFO).
- **Shown (4c), and fixed:** `docker exec ... test -d` exits 1 for a missing
  directory, and `docker exec` also exits 1 when the container is gone or
  stopped. `get` therefore reads the answer from what the probe prints
  (`present` or `absent`), never from an exit code: anything else raises.
- **Shown (4c):** uid 1000 cannot read `/public_tests` or `/private` (0700,
  root) or `/opt/sweclar`'s `harness.py`, `open_scoring_support.py` (0600)
  and `sealed_support/` (0700); `preflight.py` (0644) is readable. Checked
  by `access` and `open` on the directories; nothing in them was listed or
  read.
- The task images hold `git` and `python3` (shown model-free); arm C's
  `WRITE` and `READ` probes need both.
- That the plugin loads from `--plugin-dir` in the container, and the shape
  of a sub-agent dispatch in real stream-json: `implementer_dispatches` reads
  `subagent_type` of a tool call, which is the adapter's assumption.
- **Arm C, revision 6, needs a live preflight**: that `/roz-gate:intake` and
  `/roz-gate:spec` run as a `claude -p` prompt and carry on across
  `--resume` turns as the driver assumes (one question per turn, the record
  and the status file written to disk at the step the prose names); that
  the plugin's hooks allow the commands in a repository with no config
  block; that `bin/roz-persona --json` resolves the implementer from the
  persona file in the container; and that the model writes the status
  lines as the commands' prose gives them (`confirmed`, `incomplete: …`,
  `draft: …`, `reviewed`). `/roz-gate:spec` is given no story argument, so
  an intake record with several stories stops it at its step 0: `blocked`,
  "spec stopped before its draft". The live preflight is therefore also to
  show whether the intake confirms a single story on these tasks. From
  revision 7 the preflight runs on the candidate the pilot uses,
  `claude-sonnet-5-5`.
- **Shown (4c):** the networks, what each reaches, and nothing else
  (§ Network allow-list). That each CLI honours `HTTPS_PROXY` needs a model
  call (L1, L5 of the proposal).
- That `codex exec` as uid 1000 writes its `-o` file in `/work` of a
  container with no mount, and that `docker cp` brings it out.

## Artifact and outcome contracts

**Specification artifact** (`bundle.py`). Each arm keeps its native format.
Every file is kept as written, listed in a deterministic order with its path,
size and sha256 (`artifact-manifest.json`, with one `bundle_sha256`), and
made read-only. A link, or anything that is not a regular file, is not
collected and is listed as skipped. No model rewrites, summarizes or
improves a specification before judgment; anonymization (`anonymize.py`)
touches names only: each document is shown to the judge as `doc-NN` with its
extension, and its bytes are unchanged.

**A run's directory**, `<out>/runs/<run id>/`, written once and sealed
(`seal.json` lists every file with its hash; then everything is read-only):

| file | what it holds |
|---|---|
| `manifest.json` | the schedule entry, the protocol revision and digests, the pins, the image, the candidate model, the limits, start and end |
| `outcome.json` | the outcome and its reason, the number of calls, the artifact's file count and `bundle_sha256`, the dialogue's summary (exchanges, questions to the Client, decisions by source, open requests, unresolved items), and for arm C each session's calls and status (`intake`, `spec`), the violations, the implementer dispatches |
| `calls.json` | every candidate call's record |
| `usage.json` | one line per call of the run, the candidate's and then the Client's and Supervisor's, with its role and its place (`call`): the error class, CLI version, reported model, usage and timing, each with its telemetry class |
| `error.txt` | only when the run ended on an exception: its traceback |
| `raw/claude/` | the raw events of every call |
| `dialogue/` | B and C: `exchanges.jsonl`, `partial.jsonl` when the run's limit stopped an exchange, and the roles' raw output |
| `intake/` | C: `intake-request.md` and `intake-record.md` as the run left them (`-f` when absent); never judged |
| `artifacts/`, `artifact-manifest.json` | the specification as delivered |

**Run outcome.** Every scheduled run ends in exactly one, written once:

| outcome | meaning |
|---|---|
| `completed` | a specification was delivered; in C, `spec.md` and `technical-spec.md` are there and not empty and `spec-status.md`'s status is `reviewed` |
| `no_artifact` | the run ended well and left no specification file |
| `agent_failed` | a candidate call failed (`reason`: the adapter's error class), or a B or C turn said nothing (`empty_turn`) |
| `timeout` | a call's limit or the run's wall limit |
| `dialogue_ended` | B and C: the Client's side ended on a terminal error, the question limit included |
| `blocked` | C: a command stopped by its own prose: the intake record says `incomplete: <why>` (`reason` `intake incomplete: …`), the spec's status `draft: <why>` (`spec draft: …`), or the spec left no status file (`spec stopped before its draft`, its step 0) |
| `round_limit` | B: its turns ran out (`arm_b_turns_per_run`); C: the candidate calls of both sessions ran out (`arm_c_rounds_per_run`), the spec session not started when the intake spent them |
| `protocol_failure` | C: the spec says `reviewed` and `spec.md` or `technical-spec.md` is missing or empty |
| `invalid` | C: a record or status file holds a status that is none of the command's (`intake status …`, `spec status …`) |
| `boundary_violation` | a path outside `specification/` and `.git` changed (`workspace_changed`); in C `intake-request.md`, `intake-record.md` and `.claude/` aside (§ The stop boundary); interpreter bytecode aside (revision 9) |
| `infrastructure` | the sandbox failed, the specification could not be fetched, an evaluator call found its account out of credit (`QuotaExhausted`), or the run ended on any other exception (`reason`: its type); a container that is not the one asked for (`reason`: `container_mismatch`, an integrity violation) |

**The outcome and the artifact are recorded apart.** `outcome` says how the
run ended; `artifact_files` and the bundle say what specification it left. A
run that did not complete keeps the files it left, and they are judged only
when the caller names the run (`judge --explicit`). **A specification that is
not there is not one that could not be fetched**: the sandbox reports "none"
only when the container is shown to have no `specification/` directory
(`test -d`), in every arm. Any failure of the copy ends the run as
`infrastructure` with an empty bundle. A directory is fetched whole or not
at all, so a half-copied one is never the artifact.

**An integrity violation is not an ordinary failure.** Three adapter error
classes say that a call was not shown to be the approved instrument:
`model_mismatch`, `model_unreported` and `session_mismatch`
(`proc.INTEGRITY`). Every other class (`timeout`, `auth`, `nonzero_exit`,
`malformed_output`, `error_result`, `cli_missing`, `output_unretrieved`) is an ordinary failure of
that call; `quota` of an evaluator call ends the run `infrastructure` (§ The
shared Client/Supervisor adapter). A run in which a candidate, Client or Supervisor call ends in one
still ends in its ordinary outcome and is sealed with its history, and
`outcome.json` lists it in `integrity_violations` (role, call, class). After
sealing such a run `generate` starts no later run and exits non-zero, and
it keeps refusing while that run stands in the schedule. A judge call that
ends in one is a `failed` judgment marked `integrity_violation`, and `judge`
exits non-zero. Nothing is retried and no other model is tried.

A fourth class, `container_mismatch`, is found before any call: after
`docker start` each container is inspected (`sandbox.Docker.start`), and one
whose image, user, network or working directory is not what its `docker
create` asked for, or that has any mount or privilege, raises
`sandbox.ContainerMismatch`. The run ends as `infrastructure` with reason
`container_mismatch`, no model call made in any container, and is sealed
with the problems in `integrity_violations` (role `container`); `generate`
stops as for the others. A judge's container that mismatches leaves its
judgment directory unsealed, which stops `judge` and the ledger until the
maintainer looks.

**The run's wall limit bounds the evaluator's calls too**, in B and C:
past it no Client or Supervisor call starts, and one that starts
before it gets the time that is left when that is less than
`process_timeout_seconds`. Either way the run ends `timeout`
(`run_wall_seconds`), not `dialogue_ended`. An exchange stopped
between two calls is no exchange and leaves no line in `exchanges.jsonl`: what
was asked and the attempts made go to `dialogue/partial.jsonl`, which nothing
reads to number, answer or decide. The outcome counts them
(`dialogue.partial_exchanges`) and `usage.json` holds their calls. A call the
limit cut short is logged as that exchange's terminal error. An exchange that
anything else stops between two calls (a copy into the evaluator's place that
fails) goes to `partial.jsonl` the same way, `ended` naming the exception, and
the run ends `infrastructure`.

**Every call that ran is accounted for.** A Client, Supervisor or judge call
whose final message cannot be copied out of its container is recorded all the
same, with the ordinary error class `output_unretrieved` and the usage its
events report: the exchange ends on its terminal error (B and C
`dialogue_ended`), a judgment is sealed `failed`. And the
ledger checks every sealed run: raw call files (`raw/claude/*.jsonl`,
`dialogue/raw/*.jsonl`) that outnumber the candidate's or the evaluator's
rows in `usage.json` make it refuse every command that reads it
("accounting incomplete") until the maintainer has looked.

**Every run that starts is sealed.** Whatever is raised while a run is under
way, by the sandbox, the evaluator's container or a defect of
this code, ends it as `infrastructure` with the exception's type as the
reason and its traceback in `error.txt`, and the directory is sealed with the
history it has. `generate` then exits non-zero and starts no later run in
that invocation. The sealed run stands: a later invocation passes over it
and goes on with the next one. **Nothing is retried**, and the run is not
made again, with one exception since revision 10: a run that ended
`infrastructure` on a host or account limit outside it is run once more
(§ Revision 10).
Only a driver that is killed leaves an unsealed directory, and
`generate` stops at one until the maintainer has looked at it.

**Every container is removed, or the removal's failure is on record.** Each
container (the candidate's, a run's evaluator, the judge's, their doors and
internal networks) is started inside the `try` whose `finally` removes it,
so a startup that fails part way removes whatever it had made. After the
removal each is looked for by name (`docker container inspect`, `docker
network inspect`). Docker 29 answers "No such container" and "network ...
not found" for one that is gone (shown model-free). Anything still there, or
that could not be checked, is written to the run's `cleanup.json` (a
judgment's `record/cleanup.json`) and sealed with it. While one stands,
`generate` and `judge` refuse:

    generate stopped before <run>: runs/<run>/cleanup.json records a cleanup
    that failed (container spec479-… still exists): remove what it names by
    hand, then add "runs/<run>/cleanup.json" to <out>/cleanup-resolved.json

There is no switch. The maintainer removes the leftovers by hand and lists
the record in `<out>/cleanup-resolved.json` (a JSON list of paths under
`--out`), which lifts that refusal and no other.

These names replace the six this page gave at revision 2, which were written
before the arms existed. A failed run keeps its history and its reason and
is never run again to get a specification. Nothing is retried.

**The schedule's order is enforced.** `generate` walks the frozen schedule
from its first run. A sealed run is passed over only after it verifies
against its seal, is the run its directory is named for, was generated
under the protocol revision, protocol digest and runtime digest in force
(a run that records none of them counts as another configuration), and
records no integrity violation; otherwise `generate` stops there, as it does at a
directory that exists unsealed. The first run that is not sealed is the
next one, and `--run` may name that run only: any other id is refused with
the id of the next.

**The execution history** (`history.py`, `spec_eval.py history --out <dir>
[--run <id>]`) is read the same way, from the sealed runs and judgments,
each verified first, and nothing of it is stored. A run's events are its
candidate calls in order (each one's prompt, kept beside its raw events as
`raw/claude/NNN.prompt.txt`, its answer, session, model, usage and timing),
the dialogue's exchanges and the exchanges the limit stopped, each after
the candidate turn it came from (arm C's of revisions 2 to 5, which came
through the holder, after the candidate's calls, marked so), and the
traceback of a run that
ended on an exception; its judgments follow, with their status and verdict
counts. The Client's drafts, the Supervisor's reviews and the judge's
prompt and output are kept under `evaluator_only`.

**Langfuse payload files** (`langfuse_payloads.py`, `spec_eval.py export
--out <dir> --to <new dir> [--run <id>]`) are made from that history and
sent nowhere: one file per run and one per judgment, each holding the
OTLP/HTTP bodies and score bodies that `evals/replay/export_langfuse.py`'s
`send` would post, built with that exporter's own `span`, `attr`, `hid` and
`otlp_batches`. A run's trace has a generation per candidate call, a span
per exchange with the Client's and Supervisor's calls under it, and the
traceback of a run that ended on an exception; a judgment's trace has the
judge's call and names its run's trace. Text only the evaluator saw (the
Client's drafts, the Supervisor's reviews, the policy's decision record,
the judge's prompt and output) is replaced by its sha256 and length in
bytes. Calls carry no start time, so the spans are laid out one after
another from the run's start by each call's measured wall seconds, and the
trace says so. Ids derive from the run and judgment ids: the same history
gives the same files. The replay exporter is loaded by its path and is not
in the protocol freeze: the export runs after the evidence is sealed and
changes no outcome, so `exporter.json`, the sha256 of the copy used, is
record enough. A test sends the files
with that exporter's `send` to a loopback server on 127.0.0.1 with
throwaway keys and finds the bodies unchanged. Sending them to a Langfuse
is a separate step, not approved here.

**The report** (`report.py`, `spec_eval.py report --out <dir> --upstream
<checkout> [--to <new file>]`) is Markdown read from the same history, and
from the pinned upstream only each requirement unit's
`benchmark_visibility`, so that hidden and visible units are counted apart.
It needs no execution freeze, but the checkout must be the pinned tree, as
for `judge`. It holds one row per run (outcome and reason, what a violated
run would have ended as, candidate calls, specification files, Client
questions, decisions by source, open requests and `unresolved` items at the
end, integrity violations), the outcomes by arm, and one row per judgment
(status, verdicts per visibility, and its conditions: rubric version, judge
model, protocol digest, runtime digest). Only judgments made under the
current approved conditions (`spec_eval.conditions`: the rubric, the
evaluator model, and the execution approval's two digests) are in the main
table and in any tally, which states them. Any other judgment is listed
apart under "Judgments under other conditions (exploratory, in no tally)".
Without an approval, or with one that no longer holds for the current
protocol revision, protocol digest or runtime configuration, every judgment
is exploratory. The verdicts by arm and
visibility come by judgment ordinal: one table over every run's first `valid` judgment,
one over the second, and so on, each counting a run at most once and
saying how many runs it covers (a run's judgments in the order they
started, to the second, then by id); no judgment is chosen as the result,
and no run weighs more for being judged again. Then the ledger (per pilot
limit: used, the limit, the calls that reported no figure, enforced or
not), every call's wall seconds, tokens and cost estimate with its
telemetry class (a figure not observed is printed `unobserved`, never 0),
and a fixed closing statement: a three-task development pilot, k = 1, no
aggregate score, no claim that one arm is better than another. The
dialogue columns describe the run and the verdicts the specification;
nothing combines them into a score. Nothing in it comes from a clock or
the host: the same evidence gives the same bytes.

**The pilot's ledger** (`ledger.py`, `spec_eval.py ledger --out <dir>`) is
not a file of its own: it is read, every time, from the sealed runs and
judgments under `--out`, each verified against its seal first; a directory
that is unsealed or changed is not skipped, and nothing further starts.
Six aggregate limits in `limits.json`, all `null` until proposed:
`pilot_candidate_calls`, `pilot_evaluator_calls`, `pilot_judgments` and
`pilot_wall_seconds` are counts and time the driver measures itself, so a
run or a judgment starts only if the most it can add still fits
(`ledger.worst_case`, its inputs printed on a refusal): no overshoot.
Time is the sum of the calls' `wall_seconds`, and a call that times out is
measured through `proc.GRACE` (5 s) more, from SIGTERM to SIGKILL. So a
judgment reserves `judgment_timeout_seconds` + 5. A run reserves
`run_wall_seconds` + 5, its true worst case: its calls never overlap (B's
and C's evaluator calls are made between two candidate calls), none starts
once `run_wall_seconds` has passed since the run began, and each is given
at most the time that is left, so only the last call can end past the
limit, and by one grace at most, whatever `process_timeout_seconds` is
(to within the milliseconds the SIGKILL itself takes).
`pilot_candidate_cost_usd` and `pilot_evaluator_tokens` are usage, which no
CLI caps in flight: they are compared after the fact, so the overshoot is
one run, and neither is a spend guarantee. Usage that was not observed is
never inferred: such a call adds nothing and is counted as
`unobserved_calls`, and while a usage limit is in force and one stands,
nothing further starts until the maintainer decides. Only a usage limit may
be set to `not_enforced`. `generate` asks before every run and `judge`
before every judgment; a refusal exits 1 and starts nothing. No limit is
ever raised by the code.

**Operational constraints of the budget** (accepted for a three-task pilot,
not enforced by code). The ledger sees only the `--out` it is given, so the
aggregate limits hold only if the operator keeps to these:

- One output root per experiment. Every `generate` and `judge` of the
  experiment names the same `--out`; a run or judgment made under another
  root is not counted against this one's limits.
- One `generate` or `judge` invocation at a time. Two at once each read the
  budget before the other's spend is sealed, so both may pass a limit that
  admits one. This is already the host's standing rule: no concurrent paid
  runs.
- `ledger`, `history`, `export` and `report` only read, and may run at any
  time.

### The stop boundary (`drive_c.py`)

Arm C ends when `/roz-gate:spec` has ended (§ What each arm is given):
nothing else is started after it, and nothing of a gate, an approval or an
implementation is asked for. That it wrote the specification and nothing
else is checked as for A, B and O (`native.changed`, § The starting
repository): any path outside `specification/` and `.git` that differs from
the pinned starter is `boundary_violation` (`workspace_changed`), the paths
in `violations` and what the run would otherwise have ended as in
`ended_as`, so that a ruling can read a path differently without a rerun.
Three paths are left out besides: `intake-request.md`, `intake-record.md`
and `.claude/` (the persona file `setup` writes, and the plugin's own
working files). A cache file a turn leaves elsewhere (`__pycache__`, for
one) is a violation: a false violation is preferred to a missed one. A
violated run is not judged. Until revision 5 arm C's boundary was read
from git (the forge's refs, the working tree and the worktrees against the
initialisation commit, outside `specs_dir`); with no forge and no commit
the walk the other arms use is the one check.

**A dispatch of the implementer is not a violation** (revision 5).
`/roz-gate:spec` at `cc11456` (and at `895c54f`) dispatches the implementer persona to write
`technical-spec.md`. Revision 4 counted any sub-agent call whose
`subagent_type` is the implementer persona as `implementer_dispatched`, so
every arm C run that reached spec refinement ended `boundary_violation` and
was never judged. Each such call is recorded in the outcome as
`implementer_dispatches` (the call and the `subagent_type`), beside
`violations` and never among them, so the report can still show it. What
the implementer may change is bounded by the path check above.

`arm_c_config.json`, the Roz Gate configuration arm C's repository was
initialised with until revision 5 (its personas, `specs_dir`, and neutral
`test` and `acceptance_test` placeholders: ruling of 2026-12-19), is kept
unchanged and no longer used or frozen: the forge-free commands read no
config block.

## Judgment (`judge.py`, `rubric-v0.md`)

One judgment is one `codex exec` call that reads one sealed run's
specification against the task's reference requirement units.

- **What the judge is given**: the rubric; the task's request and the paths
  of the candidate-visible files; the reference units (`ru_id`, `name`,
  `content`); of the judgment scope, the `excluded` entries only (`unit`,
  `kind`, `judgment`, `scope`);
  the anonymized documents, each between two lines that carry a random token
  made for that judgment, as data. **It does not see the starter code**, in
  v0: a specification that relies on what the code already does is judged
  on its text alone.
- **What it is not given**: the arm, the run id, the candidate model, the
  dialogue, any usage, time or cost, the original file names, any other
  judgment. Its working directory holds its output schema. That is tested;
  that the container shows it nothing else is PR 4's probe.
- **Output**: per requirement unit one verdict (`correct`, `partial`,
  `incorrect`, `missing`), evidence (document and excerpt) and an
  explanation; six lists of observations (contradictions, unsupported
  assumptions, unresolved decisions, additional requirements, engineering
  strengths, engineering risks). **No score, of a unit or overall.**
- **Validation**: the output is of the schema; the units are the task's,
  each once; every verdict but `missing` has evidence, and `missing` has
  none; every excerpt occurs in the document it names, exactly or after each
  run of white space is read as one space (`match` says which). Anything
  else is `invalid`, kept with its reasons, and never scored or repaired. A
  call that failed is `failed`. There is no retry.
- **The judgment scope is applied as declared**: `excluded` removes exactly
  one behaviour from a unit's verdict; a `normal` entry is a record for the
  report and is not given to the judge, so nothing points it at that unit.
  No task has a scoring exception beyond that.
- **Process is recorded, the artifact is judged.** Whether a candidate asked
  the Client is run data. It never changes a verdict, and the judge cannot
  know it.
- **What is judged**: a `completed` run. A run that ended otherwise and
  still left a specification is judged only when the caller names it
  (`judge --explicit`); a `boundary_violation` and a run with no
  specification never are, but for one sealed before revision 9 whose every
  change was interpreter bytecode (§ Revision 9). A run whose files differ from its seal is
  refused, and so is one generated under another upstream pin (the commit
  or a pinned file's hash in its sealed `manifest.json`), or one that
  records none: its reference requirements are not the ones at hand. The
  task's context is read only after both checks. Another rubric, evaluator
  model, CLI version or protocol revision is no reason to refuse.
- **Each judgment is new**: `<out>/judgments/J-<utc>-<8 hex>/`, created
  exclusively, sealed. `record/` (host only) holds `manifest.json` (the
  status and its reasons, the run, the bundle's hash, the rubric's version
  and hash, the judge model requested and reported, the CLI version, start
  and end, usage and timing, the document names' mapping, the count of
  words that could reveal the workflow), the prompt, the raw reply and, when
  valid, `judgment.json`. `work/` is the judge's own directory. Judging
  again writes another directory, leaves the earlier one and the run
  byte-identical, and runs no candidate.

`rubric-v0.md` is an initial rubric: not final, not calibrated.

Kept for the report (PR 4): a requirement unit is a prose bundle of several
atomic requirements with no identifiers of their own, so the evidence and
explanations are kept fine-grained enough to study grading by atomic
requirement later without generating again; hidden and visible units are
reported separately.

## Manifest

`manifest.json` is the pilot manifest at the protocol freeze: revision 8's
10 tasks, 31 runs (the three kept tasks arm C only, the seven new ones all
four arms, k = 1), the pins, the intended models, the CLI versions the adapters were
written against, the frozen files' hashes and the limits' hash.

- **Task selection.** `task-selection.json`, above. `check` fails while it
  is absent, has no `approved_by`, does not name ten distinct tasks at the
  pinned upstream, gives a task arms that are not the design's, carries a
  malformed judgment scope, or is not the file the manifest was frozen over.
- **Schedule.** One run at a time, in an order fixed by sha256 of the seed:
  the tasks as blocks, a task's arms inside its block. The 31 run ids
  and their hash are in the manifest; `check` reproduces them.
- **Limits** (`limits.json`) hold the values of `live-preflight-proposal.md`
  § 6, `arm_b_turns_per_run` (the candidate calls of one arm B run),
  `arm_c_rounds_per_run` (the candidate calls of one arm C run, both
  sessions; until revision 5 its passes) and the six aggregate
  `pilot_*` limits (§ The pilot's ledger) among them. `approved_by` is empty.
  `pilot_evaluator_tokens` (11,000,000, the worst case worked out there) is
  confirmed with its cost: codex reports no cost, so the evaluator's cost is
  its tokens × the maintainer's price.
- **Containers** (`containers`): § Execution placement and § The images,
  as the maintainer accepted them on 2026-12-20. The doors' network
  `spec479-outside` is created once by name before the first run.
  No CLI here exposes a reliable hard token or money cap, so every limit is
  one that can be enforced from outside the model process, and none is a
  spend guarantee.

```sh
H=evals/external/swe-clar-spec
python3 $H/spec_eval.py check --manifest $H/manifest.json     # the protocol freeze holds; needs the git history
python3 $H/spec_eval.py generate --manifest $H/manifest.json  # refuses
python3 $H/spec_eval.py judge --manifest $H/manifest.json --run-dir <run>  # refuses
for t in cli manifest client policy holder bundle arms judge egress ledger history export report; do python3 $H/tests/test_$t.py || break; done
for t in context e2e; do uv run --no-project --with pyyaml python $H/tests/test_$t.py || break; done
uv run --no-project --with pyyaml python $H/tests/redproof.py   # several minutes
# by hand, with the pinned checkout and a Python that has upstream's requirements:
python $H/tests/contract_upstream.py --upstream <checkout>
```

`generate` and `judge` refuse while `check` reports a problem, the execution
manifest freeze is not established or is for another protocol revision,
protocol digest or runtime configuration, the limits' `approved_by` is empty,
a limit has no value, a model is not confirmed, an installed CLI is not at
the recorded version, or a container setting has no value. Past that they
need the upstream checkout at the pinned commit (`--upstream`) and a place to
write (`--out`). The directory of every selected task must be exactly the
pinned tree: a changed, added, untracked or ignored file there, or an index
entry git is told not to compare (assume-unchanged, skip-worktree), refuses
the command, by the task's name and never by a path. Neither has an option that selects a scripted CLI or a
sandbox other than a container. The tests reach `fake_cli/` and
`sandbox.Local` only by `unittest.mock.patch` of `sandbox.Docker` and the CLI
version check (`tests/test_e2e.py`, which also shows that no switch, manifest
key or name in `spec_eval.py`'s code selects them), or by calling `arms.run`
and `judge.judge` directly. Merging this directory approves
nothing.

### Operator

The version check runs the `--claude` and `--codex` it is given with
`--version`, and the host's own CLIs are not the runs' (the host's claude
updates itself). So the operator points them at `containers/claude-version.sh`
and `containers/codex-version.sh`. Each accepts `--version` and nothing else
(exit 2), reads the pinned image ids and the CLI from `manifest.json` (a
re-pin cannot leave one stale), and runs `docker run --rm --network none
--user 1000:1000 [--platform linux/amd64] --name spec479-version-<random>
<id> <cli> --version`, every candidate image of the three, which must agree.

```sh
H=evals/external/swe-clar-spec
docker network create spec479-outside   # once, before the first run: the doors' way out
# ANTHROPIC_API_KEY and CODEX_API_KEY are set in the driver's environment, never on a command line
python3 $H/spec_eval.py generate --manifest $H/manifest.json \
  --claude $H/containers/claude-version.sh --codex $H/containers/codex-version.sh \
  --upstream <pinned checkout> --out <out>
python3 $H/spec_eval.py judge --manifest $H/manifest.json \
  --claude $H/containers/claude-version.sh --codex $H/containers/codex-version.sh \
  --upstream <pinned checkout> --out <out> --run-dir <out>/runs/<run id>
```

The maintainer's rule: one operator, one process at a time, one `--out`
for the whole pilot (the operational constraints of the budget, § Artifact and outcome contracts).

**Attempt 4, on revision 7** (`attempt_4_2026_12_24`, the candidate on
`claude-sonnet-5-5`: `candidate_sonnet_2026_12_24`), is set up as
attempts 2 and 3 were: the SWECLAR-020 block alone, runs 01 to 04 of the
frozen schedule, one invocation each, in that order, under one new `--out`,
`~/.cache/roz-gate-research/479/pilot-attempt4` (attempts 1 to 3 are kept
as they are). Each starts only after the one before it is sealed; a refusal
or a non-zero exit stops the sequence for the maintainer. No `generate`
without `--run` is made, so runs 05 to 12 are not started. It needs the
maintainer's approval of revision 7 first (`approved_by`, both), the
candidate confirmed by P0 and P1 (`confirmed`), and arm
C's live preflight (§ Verifiable only with a real container). Revision 8
runs its 31 runs in the schedule's order under a new `--out`,
`~/.cache/roz-gate-research/479/pilot-expand10`, once the maintainer
approves it (`approved_by`, both):

```sh
gen() {
  python3 $H/spec_eval.py generate --manifest $H/manifest.json \
    --claude $H/containers/claude-version.sh --codex $H/containers/codex-version.sh \
    --upstream <pinned checkout> --out ~/.cache/roz-gate-research/479/pilot-attempt4 --run "$1"
}
gen 01-SWECLAR-020-O-r1
gen 02-SWECLAR-020-B-r1
gen 03-SWECLAR-020-C-r1
gen 04-SWECLAR-020-A-r1
```

## Files

| file | what it is |
|---|---|
| `manifest.json` | the pilot manifest, above: the protocol freeze, the execution manifest freeze's state, the rulings |
| `task-selection.json` | the approved tasks, the fallback order and the judgment scope; structure only |
| `limits.json` | the limits, **proposed**: `approved_by` is the only field that may change after the freeze |
| `live-preflight-proposal.md` | the model-free preparation's findings, and the proposed images, `containers` values, limits, network probes and live calls, each awaiting a ruling |
| `spec_eval.py` | `check` (model-free preflight), `freeze` (the protocol freeze), `generate` and `judge` (the refusal, then the live path, which has never run) |
| `arms.py` | one generation run of one arm, to its sealed directory; the delivery, relay and oracle texts |
| `drive_c.py` | arm C's driver: the plugin at the pin, `/roz-gate:intake` then `/roz-gate:spec` through arm B's relay, the end of each read from disk, the outcomes |
| `arm_c_config.json` | revisions 3 to 5: arm C's Roz Gate configuration, per task; unused and unfrozen since revision 6 |
| `task_context.py` | what a run may know of a task, from an allow-list of files; never an acceptance test |
| `native.py` | the task's native repository: its commit rebuilt on the host, the container's workspace checked against it |
| `sandbox.py` | the `docker` command lines of the candidate's and the evaluator's containers; `Local`, the tests' stand-in |
| `egress.py` | the allow-list proxy: the one door out of a run's network |
| `containers/` | the candidate's and the evaluator's Dockerfiles (§ The images), and `claude-version.sh` / `codex-version.sh`, the version check's CLIs (§ Operator) |
| `ledger.py` | the pilot's ledger, read from what stands sealed, and its aggregate limits |
| `report.py` | the pilot's report, Markdown, from the history and the units' visibility |
| `langfuse_payloads.py` | Langfuse payload files of the history, written and sent nowhere |
| `history.py` | the execution history of every run and judgment, read from what stands sealed |
| `bundle.py`, `anonymize.py` | the specification as delivered, hashed and sealed; the judge's view of it |
| `judge.py`, `rubric-v0.md` | one blind, validated judgment per call; the initial rubric |
| `cli_claude.py` | the adapter over `claude -p` |
| `cli_codex.py` | the adapter over `codex exec`; `parse_events` holds its assumed event schema |
| `client_adapter.py` | the shared Client/Supervisor loop and the dialogue's record, for arms B and C |
| `decision_policy.py` | the recommended-option policy, one function for both arms |
| `holder.py` | revisions 2 to 5: arm C's trusted holder, on #439's; unused and unfrozen since revision 6 |
| `proc.py` | what the two share: the child's environment, the bounded process, the raw event file, the telemetry labels |
| `fake_cli/` | `claude` and `codex` stand-ins that play a script file (`fake.py`): the only "model" in any test here |
| `tests/` | `test_cli.py` (the adapters on the fakes), `test_manifest.py` (preflight and refusal, on the made-up manifest in `fixtures/`), `test_client.py`, `test_policy.py` and `test_holder.py` (on the scripted replies of `scripted.py`, an invented task, and the replay forge stub in `forge.py`), `test_context.py` (the loader on an invented task tree; needs PyYAML), `test_bundle.py`, `test_arms.py` (the four arms on the scripted candidate of `runs.py`, in `sandbox.Local`; arm C on a made-up plugin and its scripted two sessions), `test_judge.py`, `test_egress.py` (the proxy against loopback stand-ins), `test_ledger.py` (the ledger on invented sealed runs), `test_history.py` (the history of scripted runs and judgments), `test_export.py` (the payload files, and a loopback send), `test_report.py` (the report), `test_e2e.py` (the pilot through `spec_eval.py`'s entry points on an invented approved manifest, with `sandbox.Docker` patched to `sandbox.Local` and the fake CLIs; the schedule's rules; the four arms of one task through `arms.run`; everything read back as ledger, history, payload files and report; needs PyYAML), `contract_upstream.py` (by hand, against the pinned checkout), `redproof.py` (each test fails on a seeded mutant; `--jobs N` tries N at a time) |

## What is not claimed

- No superiority, effectiveness or causal claim. Ten development tasks, one
  run each: no significance, and nothing held out.
- No overall specification-quality score, no final rubric, no calibrated
  judge.
- That running through a CLI behaves like upstream's API runner. It is a
  different transport; what was checked is the contract (§ The shared
  Client/Supervisor adapter), not the behaviour.
- Any budget guarantee the CLIs cannot enforce.
- That a green test here says anything about a model: the tests run fakes.
