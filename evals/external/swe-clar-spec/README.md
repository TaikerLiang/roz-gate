# Specification artifacts on SWE-Clar tasks (#479)

A pilot protocol: the same model writes a specification for the same
third-party task four ways, and an independent evaluator reads each one
against the task's reference requirements. Nothing is implemented and no
acceptance test is run.

**No model has been called. No result exists and none is claimed. The pilot is
not approved.** The protocol is frozen at revision 1; the execution manifest
freeze does not exist (§ Two freezes). This page is the protocol; the files
beside it are its model-free parts, built in four PRs. This is the first: the protocol, the
manifest and the two CLI adapters. The Client/Supervisor adapter, the four
arms, the judgment, the history and the report are not built yet, and the
sections on them say what they will be held to.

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
| **protocol freeze** | established, `protocol_revision` 1 | the task selection and its judgment scope, the schedule, the frozen files (this page, the adapters, `spec_eval.py`), the limits other than `approved_by`, and one `protocol_digest` over all of these and the revision | `spec_eval.py freeze` writes the hashes; `check` verifies them |
| **execution manifest freeze** | **not established** | the protocol revision and digest the pilot runs on, the verified model identifiers and CLI versions, the approved limits | the maintainer, and nobody else: no command here sets it |

The protocol freeze says what would be run. It authorizes nothing. A later PR
that changes a frozen file, the selection or the limits raises
`protocol_revision` and runs `freeze` again.

**An approval never survives a change of the protocol.** Two guards hold
that, each alone:

- `freeze` refuses while any approval stands: an established execution
  freeze, an `approved_by` on it, or an `approved_by` on the limits. It says
  to withdraw the approval and raise `protocol_revision`; it never withdraws
  one itself.
- The approval names what it approves: `execution_freeze.protocol_revision`
  and `execution_freeze.protocol_digest`. `generate` recomputes the digest
  from the files as they are and refuses unless both match. `check` prints
  the current digest.

The execution manifest freeze comes into being only when all of these hold
(`manifest.json`, `execution_freeze.requires`): model-free preparation is
complete (all four PRs); a live preflight, itself separately approved, has
verified the models and both CLIs; every limit has a value and is approved;
and the maintainer formally approves the manifest at a named protocol
revision and digest. Until then `generate` refuses.

## Rulings (the maintainer, 2026-12-15 and 2026-12-16)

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
- **Evaluator roles** (`codex exec`: Client, Supervisor, Judge): on the host,
  each call in a read-only sandbox (`-s read-only`) and its own working
  directory.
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
  result event's `structured_output`.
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
python3 $H/tests/test_cli.py && python3 $H/tests/test_manifest.py && python3 $H/tests/redproof.py
```

`generate` refuses while `check` reports a problem, the execution manifest
freeze is not established or is for another protocol revision or digest, the
limits' `approved_by` is empty, a limit has no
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
| `proc.py` | what the two share: the child's environment, the bounded process, the raw event file, the telemetry labels |
| `fake_cli/` | `claude` and `codex` stand-ins that play a script file (`fake.py`): the only "model" in any test here |
| `tests/` | `test_cli.py` (the adapters on the fakes), `test_manifest.py` (preflight and refusal, on the made-up manifest in `fixtures/`), `redproof.py` (each test fails on a seeded mutant) |

## What is not claimed

- No superiority, effectiveness or causal claim. Three development tasks,
  already exposed, one run each: no significance, and nothing held out.
- No overall specification-quality score, no final rubric, no calibrated
  judge.
- That running through a CLI behaves like upstream's API runner. It is a
  different transport, to be checked against upstream's contracts (PR 2).
- Any budget guarantee the CLIs cannot enforce.
- That a green test here says anything about a model: the tests run fakes.
