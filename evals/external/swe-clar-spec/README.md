# Specification artifacts on SWE-Clar tasks (#479)

A pilot protocol: the same model writes a specification for the same
third-party task four ways, and an independent evaluator reads each one
against the task's reference requirements. Nothing is implemented and no
acceptance test is run.

**No model has been called. No result exists and none is claimed. The pilot is
not approved.** The protocol is frozen at revision 2; the execution manifest
freeze does not exist (§ Two freezes). This page is the protocol; the files
beside it are its model-free parts, built in four PRs. The first two are
here: the protocol, the manifest and the two CLI adapters; the shared
Client/Supervisor adapter, the decision policy and arm C's trusted holder.
The four arms, the judgment, the history and the report are not built yet,
and the sections on them say what they will be held to.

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

## Two freezes

| freeze | state | what it fixes | who makes it |
|---|---|---|---|
| **protocol freeze** | established, `protocol_revision` 2 | the pins, the task selection and its judgment scope, the schedule, the frozen files (this page, the adapters, the policy, the holder and the #439 holder it imports, `spec_eval.py`), the limits other than `approved_by`, and one `protocol_digest` over all of these and the revision | `spec_eval.py freeze` writes the hashes; `check` verifies them |
| **execution manifest freeze** | **not established** | the protocol revision and digest the pilot runs on, the verified runtime configuration (`runtime_digest`: model identifiers, reasoning settings, CLI versions), the approved limits | the maintainer, and nobody else: no command here sets it |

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
(CLI, model id, reasoning setting) and over both CLI versions. The protocol
digest does not cover these, so the live preflight can fill them in without
a new protocol revision; the approval then names the values it verified. An
installed CLI at another version than the recorded one is refused besides.

The execution manifest freeze comes into being only when all of these hold
(`manifest.json`, `execution_freeze.requires`): model-free preparation is
complete (all four PRs); a live preflight, itself separately approved, has
verified the models and both CLIs; every limit has a value and is approved;
and the maintainer formally approves the manifest at a named protocol
revision, protocol digest and runtime digest. Until then `generate` refuses.

## Rulings (the maintainer, 2026-12-15 to 2026-12-18)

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
  container (§ Execution placement).

## Tasks and judgment scope

`task-selection.json` is the approved selection. It records structure only:
no requirement text, value, threshold, formula, reference answer or test
detail. The pool is the five tasks #464 already exposed; SWECLAR-068 is
excluded (#476); no other task was opened. The three are development cases,
never held-out evidence.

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
| C | Full Roz Gate | the plugin at `v2.26.0` (`89a4c59`), from intake to an approved specification; its questions reach the same Client through a trusted holder; the external driver stops the run when `ready-for-dev` is set |
| O | Oracle | the complete reference requirements upfront; no client interaction, no plugin |

Arm O's output is a model-written specification under complete information.
It is a reference condition, not the ground truth and not an upper bound.

### Held equal

The candidate model and its reasoning setting; the initial task request; the
candidate-visible materials; the container image and workspace; the external
time and resource limits; the minimum the specification must contain; the
Client and Supervisor configuration (B and C); the recommended-option policy
(B and C); the rubric and the judge.

### Known unavoidable differences

- **Workflow.** A and O are one pass. B is a dialogue. C is the plugin's
  loop: several agents, several passes, review and approval gates.
- **Tool access.** C has the plugin, its hooks and a forge (a local stub).
  A, B and O have none of them.
- **Session structure.** A, B and O are one session each. C is one session
  per pass plus the sub-agents it dispatches.
- **Authorization.** C's workflow approvals are given by a deterministic
  holder when their conditions hold. No other arm has gates to approve.
- **Information.** O is given the reference requirements. B and C get only
  what the Client releases. A gets neither.
- **Format.** Each arm keeps its native specification format; C may leave
  several documents. A format can reveal its workflow to the judge, so the
  judge's blinding to the arm is not complete.

An observed difference between arms is therefore a difference between whole
conditions. It does not isolate any Roz Gate component.

## Execution placement

- **Candidate** (`claude -p`, arms A, B, C, O): each run in its own Docker
  container, workspace and session.
- **Evaluator roles** (`codex exec`: Client, Supervisor, Judge): in a container
  of their own, with only their own working directory mounted. Ground truth
  reaches them in the prompt. No upstream checkout and no acceptance test is
  in the container. This ruling of 2026-12-16 replaces the one of 2026-12-14,
  which ran these roles on the host: `codex exec -s read-only` stops writes,
  not reads. **Not built yet**: PR 3 builds it, PR 4 probes it.
- **Ground truth** (reference requirements, hidden tests, reference
  implementation) is never mounted into a candidate container. Arm O's
  reference requirements are the one exception, and only those.
- A candidate reaches the Client through one adapter endpoint and nothing
  else of the evaluator: no other arm's artifacts, no judgment, no holder
  state, no evaluator credential or log.

Isolation is a property to be shown by probes with positive and negative
controls (PR 4), not an instruction in a prompt.

## Models and CLIs

Both are **intended**, and none is confirmed until the live preflight, which
needs its own approval. `manifest.json` records them with `confirmed: false`.

| role | model | through | identifier |
|---|---|---|---|
| candidate | Claude Opus 5.5 | `claude -p` | `claude-opus-5-5` (intended) |
| Client, Supervisor, Judge | OpenAI GPT-6 Sol | `codex exec` | **not known**: `null` in the manifest, never guessed |

There is no fallback anywhere. `--fallback-model` is never passed. A model a
CLI reports that is not the one requested ends the call as `model_mismatch`.
A model that cannot be selected or verified is reported and stops the work
for a maintainer decision. There is no model gateway and no direct API call.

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
  `timeout`, `auth`, `nonzero_exit`, `malformed_output`, `model_unreported`
  (`claude` only), `error_result`, or no error. The first that applies, in
  that order.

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
- `codex` has no `model_unreported`: no `codex exec --json` event is known
  to carry a model, so failing on its absence would fail every call on an
  assumption. Its reported model is recorded `unavailable`, never taken to
  be the requested one, and whether the evaluator's model can be verified at
  all is a live-preflight blocker below.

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
code path for arms B and C. Arm B calls it with the candidate's message; arm
C's holder calls it with the forge comment's item. The text is sent as it is:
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
| `client.supervision_failed` | a call ended in an adapter error class, `session_mismatch` and `model_mismatch` included: its output is never used | retryable |
| `client.question_limit` | `client_questions_per_run` is reached | no such limit |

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
  tests (§ Execution placement). Until PR 3 builds that container, nothing
  enforces it.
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
the project context) is given by the caller. The loader is PR 3's, with arm
O, which needs the same units. Nothing here opens a task directory.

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
there); wiring arm C to it is PR 3's.

If the loop asks an item again while its request is open, that request stays
open and the run ends `blocked`. A question id used twice in one comment is
two items.

The run's time limit is checked before each item, not inside one: an exchange
under way may outlive it by its remaining calls, each bounded by
`process_timeout_seconds`. Ending a run at its limit is the driver's (PR 3).

## Fake-CLI contract tests, and real CLI integration

**What the tests here prove.** `tests/test_cli.py` runs each adapter against
`fake_cli/`, a stand-in that plays a script. It proves how the adapter
handles the events it is given: the command line it builds, the raw file,
the timeout and the process group, the error class, the labels, the child's
environment. For `claude` the scripted events use field names seen in saved
stream-json of earlier runs. For `codex` they use the adapter's own
assumption. A green run says nothing about either real CLI, and nothing
about a model.

**Real CLI integration verification has not been done.** It is the live
preflight (Phase 7), which needs its own approval.

### Live-preflight blockers

The pilot cannot be proposed for execution while these stand:

1. **The `codex exec --json` event schema is not verified.** The installed
   CLI does not document it. The adapter's whole belief about it is
   `cli_codex.parse_events` (`thread.started` with `thread_id`,
   `turn.completed` with `usage`, `turn.failed`, `error`).
2. **The model identifier for GPT-6 Sol is not known.** It is `null` in the
   manifest.

### Also to verify at live preflight

- That `claude-opus-5-5` selects Claude Opus 5.5.
- **Effective model**: that `claude`'s `system/init` event reports the model
  under exactly the requested identifier (the adapter compares the two
  strings; an alias resolved to another spelling would read as
  `model_mismatch`); whether `codex exec --json` reports the model at all. If
  it does not, the evaluator's effective model is `unavailable` and cannot be
  verified from the events. If it does, every event's report is compared,
  not the first one only.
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
  patterns in both adapters are guesses).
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
- **Evaluator credentials**: how the codex credential enters the evaluator's
  container. The live-preflight proposal (PR 4) has to say.
- **Invalid envelopes**: how often a role's output fails validation under
  `--output-schema`.
- **Docker**: the adapters run a local process. How `claude` runs inside a
  candidate container, and that a timeout ends the container's processes, is
  PR 3's.

## Artifact and outcome contracts

Implemented in PR 3; fixed here so the manifest is frozen over them.

**Specification artifact.** Each arm keeps its native format. Where
applicable it states functional requirements, business rules, acceptance
criteria, assumptions and unresolved decisions; further engineering content
is allowed. Every file is kept as written, listed in a deterministic order
with its path and sha256, and made read-only. No model rewrites, summarizes
or improves a specification before judgment; anonymization touches paths and
metadata only.

**Run outcome.** Every scheduled run ends in exactly one, written once:

| outcome | meaning | whose |
|---|---|---|
| `specification_delivered` | the run ended on its own and left a specification | candidate |
| `no_specification` | the run ended on its own and left none | candidate |
| `blocked` | arm C could not legitimately reach `ready-for-dev` (stalled, or a mandatory decision unresolved) | candidate |
| `limit_reached` | a frozen time or interaction limit ended it | candidate |
| `stop_boundary_violation` | arm C dispatched an implementer or changed a product file | candidate |
| `instrument_error` | an adapter error class, an isolation breach, or an evaluator-side failure | instrument |

A failed run keeps its history and its terminal reason and is never run
again to get a specification. A judgment failure is a third kind, recorded
with the judgment and never turned into a score.

## Design considerations for PR 3

- **A requirement unit is a prose bundle.** Each unit holds several atomic
  requirements and gives them no identifiers of their own; the number of
  rules per unit varies by about an order of magnitude.
- **The verdict contract stays at the unit**, as #479 states it: `correct`,
  `partial`, `incorrect` or `missing` per requirement unit. No new aggregate
  scoring method is introduced.
- **Judgments stay fine-grained underneath.** Each verdict keeps its reasons,
  its evidence and its observations in enough detail that the same
  specification corpus can later be used to study grading by atomic
  requirement, without running generation again.
- **Hidden and visible units are reported separately.** A visible unit
  restates public text, so a verdict on it mostly measures copying.
- **Process is recorded, the artifact is judged.** Whether a candidate
  noticed an ambiguity, asked the client or recommended an option is run
  data, reported beside the verdicts. It never changes one: a specification
  that guessed and matches the ground truth is correct on that requirement;
  one that omits or misstates it gets the normal rubric. The judge is given
  neither the clarification history nor the arm identity.
- **The judgment scope is applied as declared**: `excluded` removes exactly
  one behaviour from ground-truth correctness; `normal` changes nothing in
  the judgment and only marks a point to record.

## Manifest

`manifest.json` is the pilot manifest at the protocol freeze: 3 tasks × 4 arms × k = 1, 12
runs, the pins, the intended models, the CLI versions the adapters were
written against, the frozen files' hashes and the limits' hash.

- **Task selection.** `task-selection.json`, above. `check` fails while it
  is absent, has no `approved_by`, does not name three distinct tasks at the
  pinned upstream, carries a malformed judgment scope, or is not the file the
  manifest was frozen over.
- **Schedule.** One run at a time, in an order fixed by sha256 of the seed:
  the three tasks as blocks, the four arms inside each block. The 12 run ids
  and their hash are in the manifest; `check` reproduces them.
- **Limits** (`limits.json`) are proposals. `approved_by` is empty. Two have
  a ruled value (one recommendation follow-up, no infrastructure retry); the
  resource limits are `null` until `LIVE-PREFLIGHT-PROPOSAL.md` (PR 4)
  proposes them.
  No CLI here exposes a reliable hard token or money cap, so every limit is
  one that can be enforced from outside the model process, and none is a
  spend guarantee.

```sh
H=evals/external/swe-clar-spec
python3 $H/spec_eval.py check --manifest $H/manifest.json     # the protocol freeze holds; needs the git history
python3 $H/spec_eval.py generate --manifest $H/manifest.json  # refuses
for t in cli manifest client policy holder; do python3 $H/tests/test_$t.py || break; done
python3 $H/tests/redproof.py
# by hand, with the pinned checkout and a Python that has upstream's requirements:
python $H/tests/contract_upstream.py --upstream <checkout>
```

`generate` refuses while `check` reports a problem, the execution manifest
freeze is not established or is for another protocol revision, protocol
digest or runtime configuration, the limits' `approved_by` is empty, a limit has no
value, a model is not confirmed, or an installed CLI is not at the recorded
version. Merging this directory approves nothing.

## Files

| file | what it is |
|---|---|
| `manifest.json` | the pilot manifest, above: the protocol freeze, the execution manifest freeze's state, the rulings |
| `task-selection.json` | the approved tasks, the fallback order and the judgment scope; structure only |
| `limits.json` | the limits, **proposed**: `approved_by` is the only field that may change after the freeze |
| `spec_eval.py` | `check` (model-free preflight), `freeze` (the protocol freeze), `generate` (the refusal only, in this PR) |
| `cli_claude.py` | the adapter over `claude -p` |
| `cli_codex.py` | the adapter over `codex exec`; `parse_events` holds its assumed event schema |
| `client_adapter.py` | the shared Client/Supervisor loop and the dialogue's record, for arms B and C |
| `decision_policy.py` | the recommended-option policy, one function for both arms |
| `holder.py` | arm C's trusted holder, on #439's |
| `proc.py` | what the two share: the child's environment, the bounded process, the raw event file, the telemetry labels |
| `fake_cli/` | `claude` and `codex` stand-ins that play a script file (`fake.py`): the only "model" in any test here |
| `tests/` | `test_cli.py` (the adapters on the fakes), `test_manifest.py` (preflight and refusal, on the made-up manifest in `fixtures/`), `test_client.py`, `test_policy.py` and `test_holder.py` (on the scripted replies of `scripted.py`, an invented task, and the replay forge stub in `forge.py`), `contract_upstream.py` (by hand, against the pinned checkout), `redproof.py` (each test fails on a seeded mutant) |

## What is not claimed

- No superiority, effectiveness or causal claim. Three development tasks,
  already exposed, one run each: no significance, and nothing held out.
- No overall specification-quality score, no final rubric, no calibrated
  judge.
- That running through a CLI behaves like upstream's API runner. It is a
  different transport; what was checked is the contract (§ The shared
  Client/Supervisor adapter), not the behaviour.
- Any budget guarantee the CLIs cannot enforce.
- That a green test here says anything about a model: the tests run fakes.
