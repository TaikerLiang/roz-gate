# Specification artifacts on SWE-Clar tasks (#479)

A pilot protocol: the same model writes a specification for the same
third-party task four ways, and an independent evaluator reads each one
against the task's reference requirements. Nothing is implemented and no
acceptance test is run.

**No model has been called. No result exists and none is claimed. The pilot is
not approved.** This page is the protocol; the files beside it are its
model-free parts, built in four PRs. This is the first: the protocol, the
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
- classify the call: `cli_missing`, `model_mismatch`, `timeout`, `auth`,
  `nonzero_exit`, `malformed_output`, `error_result`, or no error. The first
  that applies, in that order.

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

### To verify at live preflight

Nothing below has been checked against a live call.

- **Model identifiers**: that `claude-opus-5-5` selects Claude Opus 5.5, and
  the identifier `codex` accepts for GPT-6 Sol.
- **Effective model**: that `claude`'s `system/init` event reports the model
  under exactly the requested identifier (the adapter compares the two
  strings; an alias resolved to another spelling would read as
  `model_mismatch`); whether `codex exec --json` reports the model at all. If
  it does not, the evaluator's effective model is `unavailable` and cannot be
  verified from the events.
- **`codex exec --json` event schema**: the installed CLI does not document
  it. The adapter's whole belief about it is `cli_codex.parse_events`
  (`thread.started` with `thread_id`, `turn.completed` with `usage`,
  `turn.failed`, `error`).
- **Reasoning settings**: `claude --effort <level>`; for codex the config key
  `model_reasoning_effort`, which the installed help does not list. The
  manifest proposes no level yet.
- **`codex exec resume`**: that `-m`, `-s`, `-C`, `-o` and `--json`, given
  before `resume`, apply to the resumed session (its own help lists only `-c`
  and `--last`).
- **Session ids**: that `claude --resume <id>` keeps reporting the same id.
  The adapter returns the id the CLI reported, to continue with.
- **Structured output**: that `claude --json-schema` puts the object in the
  result event's `structured_output`.
- **Authentication**: which credential each CLI uses unattended, the variable
  that carries it, and the wording of an authentication failure (the `AUTH`
  patterns in both adapters are guesses).
- **Background models**: whether `claude -p` calls a second model for its own
  housekeeping. `models_seen` in the record lists every model the events name.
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

## Manifest

`manifest.json` is the pilot's frozen manifest: 3 tasks × 4 arms × k = 1, 12
runs, the pins, the intended models, the CLI versions the adapters were
written against, the frozen files' hashes and the limits' hash.

- **Task selection.** The three tasks are the maintainer's choice among the
  five already exposed by #464, and are under review. The manifest names
  `task-selection.json`, which does not exist yet; `check` fails, saying so,
  until it exists with an `approved_by`. Its shape: `upstream_commit` (the
  pin), `tasks` (three of `{"id", "rationale"}`), `approved_by`.
- **Schedule.** One run at a time, in an order fixed by sha256 of the seed:
  the three tasks as blocks, the four arms inside each block. It is `null`
  until the selection is approved; `freeze` then writes the selection's hash,
  the 12 run ids and the schedule hash, and `check` verifies all three.
- **Limits** (`limits.json`) are proposals. `approved_by` is empty, and most
  values are `null` until `LIVE-PREFLIGHT-PROPOSAL.md` (PR 4) proposes them.
  No CLI here exposes a reliable hard token or money cap, so every limit is
  one that can be enforced from outside the model process, and none is a
  spend guarantee.

```sh
H=evals/external/swe-clar-spec
python3 $H/spec_eval.py check --manifest $H/manifest.json     # fails today: no approved task selection
python3 $H/spec_eval.py generate --manifest $H/manifest.json  # refuses
python3 $H/tests/test_cli.py && python3 $H/tests/test_manifest.py && python3 $H/tests/redproof.py
```

`generate` refuses while `check` reports a problem, the limits' `approved_by`
is empty, a limit has no value, or a model is not confirmed. Merging this
directory approves nothing.

## Files

| file | what it is |
|---|---|
| `manifest.json` | the pilot manifest, above |
| `limits.json` | the limits, **proposed**: `approved_by` is the only field that may change after the freeze |
| `spec_eval.py` | `check` (model-free preflight), `freeze` (writes the hashes and the schedule), `generate` (the refusal only, in this PR) |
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
