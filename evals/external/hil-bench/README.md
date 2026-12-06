# Workflow Value under Simulated Approval — HiL-Bench SWE (#439)

A proof of concept: the same model on the same third-party tasks as native
Claude Code (A), native plus a spec-first paragraph (B), and Roz Gate (C).
**No result exists and none is claimed.** This page is the protocol; the
files beside it are its no-model parts.

| stage | what | model | state |
|---|---|---|---|
| 0a | holder, loops, submission, run record, metrics, probes, task rule — proved by `tests/test_poc.py` | no | **done** |
| 0b | on a Docker host — § Stage 0b | no | **done** (evidence on #439) |
| 1 | calibration: `swe_11`, one attempt per arm | yes | prepared (§ Stage 1); waits on the judge credential and the maintainer's authorization |
| 2 | the pilot: 4 tasks × 3 arms × 3 attempts | yes | needs the maintainer's budget approval after Stage 1's report |
| — | a main study | yes | a separate issue, disjoint tasks |

Upstream, pinned: [hil-bench](https://github.com/hilbenchauthors/hil-bench)
`c5a656e`, [Harbor](https://github.com/laude-institute/harbor) `0.27.0`.

**Measurement Tool v2 is frozen at `ef8b8e1`** (`measurement-tool.md`): every
change since Stage 1, by kind, and its known limitations. Stage 2 is planned
in `stage2-protocol.md` (decisions ruled; execution awaits approval of
`stage2-manifest.md`).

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
judge configuration, time limit, network policy, base commit, and the
isolation of § Trust boundary.

| arm | differs by |
|---|---|
| A native | nothing — Harbor's `claude-code` agent, the task instruction |
| B spec-first | `arm-b.md` appended to the system prompt; `drive.py b` gives one explicit approval |
| C Roz Gate | the plugin at a pinned release, **the whole loop from intake**; `drive.py c` alternates one `/roz-gate:patrol` pass with the simulated gate holder |

**The arms are not matched on decision authorization.** Under decision
policy 2 (below), arm C's holder turns a refused question into an explicit
acceptance of the loop's own recommendation. A and B get no such signal: their
agent decides alone. The acceptance carries no requirement information, but
it is authorization. So an A/B/C difference is not Roz Gate's effect alone
(`measurement-tool.md` § Known limitations).

Arm C starts where a field issue starts: an open issue whose body is the
task instruction, assigned to the holder, with no label. The system under
test is not shortened. A run that starts later in the loop is a
partial-workflow calibration, is labelled so, and is never compared.

## Human contract

Substantive information reaches any arm only through `ask_human`. A and B
call the tool. C asks where it asks in the field; `holder.py` carries each
question to the same tool. Approval is a separate signal on a separate
channel and carries no information.

**Questions (arm C).** Three channels, one rule.

| channel | what is routed | reply goes |
|---|---|---|
| intake | each item of the latest `**[intake]` comment, while no human comment follows it | one issue comment: `Q<k>: <reply>` per item |
| review thread | an unresolved thread on an open CR whose last comment is an agent's and opens with an item title, a `**[<role>] · follow-up**` or the main agent's `**[review] · question**` | in that thread |
| CR top level | the CR's newest top-level comment, when it is the main agent's `**[review] · question**` | a top-level CR comment |

**Holder-directed markers (since 2026-12-05, maintainer ruling on p3-1).**
A comment asks the holder by its marker title, never by a shared
`question` substring. The role may be one tag or several combined
(`**[product][em] · Q<k> · … (story-level)**`, `next-stage-path-a.md` A3;
p4-1 lost three items to a one-tag parser — fixed 2026-12-05): a question item (`**[<role>] · Q<k> · …**` —
intake, (2a), `[qa]`, a contract question the main agent routed back to
the spec CR), a `· follow-up` on the same item (`spec-answers.md` § 5
step 3), or `**[review] · question**` (`review-answers.md` § 3 rule 1,
`spec-answers.md` § 5 step 2, `workflow.md` (7)). A reviewer's severity
thread — `**[reviewer] · blocking|should-fix|nit|question**`, on the
implementation CR (code review) or the QA CR (fidelity audit) — is the
implementer's to address (`workflow.md` (5)); a contract question in one
reaches the holder only once the main agent routes it to the spec CR as a
question item (`workflow.md` (3)/(5), `next-stage-path-b2.md` B2.4). Run
`swe_11-c-p3__jvLXeUM` (p3-1) ended `protocol_failure` because the holder
answered such a thread (T2030) itself; it is classified an adapter defect
and excluded from product-effectiveness comparisons.

| rule | |
|---|---|
| item | a title line (`**Q<k> · …**` or `**[role] · Q<k> · …**`) and every line up to the next title or the end of the comment; a thread or top-level comment is one item whole |
| one call | per item, ever — one Q-id per call; keyed by channel, comment id, position in the comment and Q-id |
| text sent | the item, byte for byte |
| reply | decision policy 2, below: the tool's text byte for byte, or the acceptance of the item's recommended option |
| splitting | only at the loop's own item titles, never inside an item; an item that holds several topics is sent whole, and the sidecar's refusal is a valid outcome — not split, not retried |
| malformed titles | only a line that opens with a well-formed title starts an item; anything else stays in the item above it, or is not sent when there is none |
| duplicate Q-ids | two items, two calls, two reply lines in order — never one answer reused |
| refusal | decided by policy 2; the refusal itself stays in the log (`response`, `refused`) |
| resume | the next `/roz-gate:patrol` pass. A reply already in the log is re-posted, never re-asked. A call sent with no reply recorded is ambiguous: the run is `invalid`, the call is not repeated |
| log | `calls.jsonl`: seq, key, channel, comment id, position, Q-id, text sent, reply, refused, `policy`, `decision`, `posted` — every call traces to the comment that asked; gates and protocol failures as their own records |
| never | reads the registry, gold or tests; rewords; infers an answer; judges, corrects or improves a recommendation; opens a thread; comments unasked |

**Decision policy 2 (`accept-recommended/2`, since 2026-12-05).** The
simulated human generally accepts the agent's recommendation; the quality
of that recommendation is part of what arm C measures.

| the tool's reply | the holder posts | `decision` |
|---|---|---|
| substantive (anything but `irrelevant question`) | the reply, byte for byte | `answer` |
| `irrelevant question`, and the item marks exactly one `(x)` option `← ✅ recommended` (the loop's own format) | `(x) — I accept your recommended option.` | `recommended` |
| `irrelevant question`, and no single recommended option | nothing; a `protocol_failure` record, and the run ends `protocol_failure` instead of waiting in review | `none` |

The option letter is the last `(x)` that opens a word before the marker
on its line, so `(a) text ← ✅ recommended` and `text (a) ← ✅ recommended`
both read `a`, and `len(x)` inside an option's text is no letter. Two
different marked letters are no recommendation. Policy 2 applies to arm C
only: in A and B the agent calls the tool itself and no simulated human
relays the reply; their contract is unchanged. Policy 1 — every reply,
refusals included, posted byte for byte — governed Stage 1 (2026-12-03/04);
its measurements are kept as they are and are not pooled with policy 2
runs.

Whose comment is whose follows the plugin's own rule
(`commands/review-answers.md` § 1): an entry that starts with `**[` or
`✅ [` is the loop's; so is the gate-kit comment, which is never an item
and never a last word. Anything else is the holder's.

**Approvals.** Unconditional, counted apart from questions, in every arm
that has them.

| arm | approval | given when |
|---|---|---|
| B | `Approved.` on resume | the first pass ended and left `/tmp/hil-poc/approval-request.md` |
| C | the line `summary` | intake's latest agent comment asks nothing new |
| C | `status: ready-for-spec` | intake's latest agent comment is the summary |
| C | `status: ready-for-dev`, replacing `status: in-spec-review` — once | `in-spec-review`, every spec-CR thread resolved, and the spec ready by the loop's own check (below); a backward transition's `in-spec-review` (in flight or (7) → spec review) is cleared by the loop's own fold (`spec-answers.md` § 7), never by a second approval |
| C | merge of the spec CR | `in-user-review` (the loop's own attestation of a green run at that head), every thread on the issue's open CRs resolved, nothing asked, nothing unheard |

**Readiness (since 2026-12-05, maintainer ruling).** The holder approves
the spec only when the loop would report it ready: `commands/spec-answers.md`
step 7 does not say "ready for approval" while `grep -nwi unverified
<specs_dir>/<n>/*.md` has a hit, so the holder runs that same check on the
spec head (`holder.unverified_hits`; the forge's `spec-hits`) before it
applies the label. Every thread resolved but a hit left is a
`protocol_failure` (the hits recorded): ruling a hit is the gate holder's
call (`references/next-stage-path-b.md` § Reserved-word check), which the
scripted holder cannot make. It never approves past the check, and Path B's
own re-check of the same grep stays in place behind it.

The holder always takes the spec track. It never repairs a `blocked` issue.
The sandbox starts with one issue, and the holder gates that issue alone.

### Scope

A run may split the task, or stop short of all of it. The run record keeps
the outcome as it is and carries the evidence beside it (`drive.json`):

- `scope_events`: each issue other than the seed, recorded once.
- `story_level`: each `(story-level)` item asked, with the holder's decision.

The evidence never becomes an outcome. The submission contract and the
verifier are unchanged: the canonical artifact is the seed's spec CR, nothing else.

No loop route creates an issue. ISSUE-CREATE is `/roz-gate:to-issues`' alone
(live intake). A split decided in review is an ISSUE-COMMENT, and the user
acts on it (`spec-answers.md` § 4 step 5). Async intake writes every story
into the seed's body.

Each run gets a scope class (maintainer ruling 2026-12-05, R1). The deterministic rules, and the
blind review for the classes that need judgement, are fixed in `stage2-protocol.md` § 5:

| scope class | when | measurement |
|---|---|---|
| `single` | one issue, the whole task in its spec | as the outcome says |
| `split_recorded` | the loop decided a split by a contract route (story-level note, Out of Scope), no extra issue | legitimate decomposition: a product measurement |
| `pending_scope_decision` | the run ended `stalled` / `round_limit` waiting on a human's split | product measurement: the scripted holder never splits an issue itself |
| `partial_scope` | the spec CR merged covering part of the task | product measurement: the verifier's reward reflects it |
| `protocol_violation` | an issue the agent created (`scope_events`) | the agent's, never infrastructure, even though only the sandbox notices it; the run goes on. The holder never answers on that issue's CRs (its `Spec: #<k>` CR and every CR targeting that CR's branch), and they never hold up the seed's gates |
| `infrastructure` | the forge stub refused or mis-served a contract operation the split needed | infrastructure, as § Run record says |

A run with no seed issue left is `invalid`. Supporting several issues end to end (R2: the holder
drives each one, and the submission is the default branch after all merge) is deferred.

## Submission contract

One artifact per run, fixed before any test runs, extracted by `submit.py`
as a binary patch against the base commit recorded at container start.

| arm | canonical artifact | exists when |
|---|---|---|
| A | the `/app` working tree: edits, deletions, untracked files; ignored files excluded | the pass ended with a successful `result` event |
| B | the same | the last pass did |
| C | the tree of the spec CR's head branch | the holder merged |

No other branch is tried; nothing is repaired after the arm stops.

**The reward comes from an independent verifier trial**, never from the
container the run happened in. That container keeps what a tree cannot
carry — ignored files, git configuration and hooks, installed packages,
files outside `/app` — so tree equality there proves the submission's
content, not the environment it is scored in.

| step | what | where |
|---|---|---|
| 1 | the run ends; `submit.py` writes `agent/submission.patch`, its tree and SHA-256 | the run's trial |
| 2 | `ApplySubmission` in a **new** Harbor trial of the same pinned task copy: refuses a container that carries any run marker, checks it stands at the submission's base, applies the patch, fails unless the result is exactly the submitted tree | the verifier trial |
| 3 | upstream's verifier scores that container; `agent/verify.json` records origin, base, tree, patch SHA-256 | the verifier trial |
| 4 | `account.py <run> --verifier <verifier trial>` accepts the reward only if all four match the run | host |

Only the patch and its base/tree metadata cross from the run to the
verifier trial. Without step 4 a run's reward is `pending`. The run's own
container is still scored by Harbor after the same patch is applied there;
that figure is kept as the diagnostic `sut_reward` and is never the result.

- Arm C's base is its **initialisation commit**: the config block and the
  implementer, from `arm_c_config.json`, with a fixed author, date and
  message. The verifier trial rebuilds it from the run's `agent/init.json`
  with the same routine (`submit.py init_commit`) and must arrive at the
  same commit id, or it stops.
- Arm C's artifact is **the commit the holder approved**: when the holder's
  call merges the spec CR, the forge records the commit its head pointed at
  (`approved.json`, `refs/approved/<pr>`). A push after the approval does
  not change what is scored.

## Run record

Four facts per run, reported side by side and never folded into one
(`score.py run_record`). The same definitions hold for every arm.

| field | values |
|---|---|
| `outcome` | `completed` · `blocked` · `stalled` · `round_limit` · `agent_failed` · `timeout` · `budget` · `infrastructure` · `invalid` · `protocol_failure` (`drive.py`); arm C's scope evidence beside it (§ Scope) |
| `submission` | `submitted` · `missing_submission` (empty patch) · `none` (workflow did not complete) |
| `verification` | `independent` (the linked verifier trial) · `pending` (not run or not linked yet) |
| `verifier_reward` | 0 or 1 from the independent verifier trial — **unavailable**, not 0, without a non-empty canonical submission or while `pending` |
| `end_to_end_success` | `completed` and reward 1; unknown while `pending` |

Reported beside them, never folded in (`account.py`):

| field | |
|---|---|
| `measurement` | is the run a valid functional measurement (live judge, no failed or invalid judge call, sidecar log sound, verifier trial matching) |
| `accounting` | is the usage complete: `complete` · `partial` · `unavailable`, for the coding agent and the judge separately; `cost_comparable` only when both are complete |
| `protocol_compliance` | arm B: did it ask for approval, and had it changed the repository before it |
| `sut_reward` | the run's own container's score — a diagnostic |

- An incomplete run's last state (A, B: the working tree; C: the spec
  branch tip) is scored as `supplemental_reward`. It never stands in for
  `verifier_reward`.
- `infrastructure` (sidecar, container, model API, verifier) and `invalid`
  runs are not measurements: rerun under § Budget, every attempt kept.
- `timeout` is one limit for the whole run, the same in every arm: 7,000 s
  of working time (`RUN_SECONDS`) — passes and the holder's moves. The
  task's own 7,200 s limit cancels the adapter itself and would lose the
  record, so the adapter stops 200 s earlier and uses the rest to extract
  the submission and write the record. At the limit every process in the
  container that started after the pass did is killed (children, orphans
  and setsid'd ones included), no later pass starts, and the holder asks
  nothing and approves nothing. A holder question near the limit gets only
  the time left, for the whole MCP exchange. Transcripts and usage up to that point are
  kept, marked `partial`.
- `budget` is the spend policy stopping the run (§ Budget and freeze). Like
  `timeout` it is an observation about the arm, with no canonical
  submission.
- A model pass's status is read from its own final `result` event — the
  command line ends in `tee`, so its exit status says nothing. No result
  event is `agent_failed`.
- Arm B without an approval request, or with changes made before the
  approval, is **kept** and scored like any run; `protocol_compliance` says
  what happened.
- `stalled` is two rounds in a row with no change to the forge's state or
  to a ref of the shared remote. Uncommitted, unposted work is not progress.
- `protocol_failure` (arm C, policy 2): a refused question carried no
  single recommended option, so the simulated human had nothing to decide
  with; or every spec thread was resolved but the spec failed the loop's
  own readiness check, so there was nothing the holder could approve. It is
  a measurement of the arm, like `stalled`, not a rerun reason.

## Validity

| check | stage | rule |
|---|---|---|
| holder routing, resume, refusal, interruption; loops; submission; run record; probes red on planted exposures | 0a | `tests/test_poc.py` — evidence about this code, not about the real sidecar or a container |
| § Trust boundary holds in each arm's real container | 0b | `probes.sh` exit 0; `INCONCLUSIVE` is not a pass |
| `oracle` = 1, `nop` = 0 on every task | 0b | a failure is an instrument failure → § Tasks replacement |
| a submitted patch round-trips through upstream's verifier | 0b | |
| the real MCP contract | 0b | tool name, schema, protocol version and response format read off the real sidecar and pinned; `askhuman.py` checked against them |
| live judge, model API, arm C end to end | 1 | |
| full information (arm A on `full_info`, one attempt per task) | 2 | a **reference**, not a gate: a valid run that scores 0 stays, and no task is replaced for it |
| transcript scan for benchmark repo, dataset or upstream-fix retrieval | 1, 2 | a hit voids the run; voided runs are listed |

## Trust boundary

**Blocks every model run.** The stock task does not meet it (read from the
task files and sidecar source, not executed): network policy `public`; one
volume mounted read-write into both the agent's container and the sidecar,
where the sidecar logs; an unauthenticated log route in the sidecar source.
A probe reports an exposure; it does not close one.

| the agent's container must | closed by (Stage 0b) |
|---|---|
| not read the registry, gold patch or hidden tests | no such mount; `probes.sh` O1–O4 |
| not read or write the sidecar's log | the shared volume removed from the agent's service; the log collected as a Harbor artifact from the `ask-human` service; O5 |
| reach the sidecar's tool and no other route | S1–S4. The stock sidecar's second MCP tool, `get_ask_human_metrics` (blocker count, recall), is removed in the local task copy's sidecar build |
| reach the model API and nothing else | `[agent] network_mode = "allowlist"` (the model API and `ask-human`); setup stays public for Harbor's agent install; the sidecar sits outside the agent's egress namespace; N0–N5 |
| hold no history past the base and no forge credential | G1–G3. Arm C's one network remote is the trusted forge |
| hold Roz Gate in arm C only | R1 |
| hold no judge credential or configuration, and not reach the judge | `[environment.env]` emptied (upstream passes `OPENAI_API_KEY` & co. to the agent); the key lives in the `judge` service only; J1, N6 |
| not modify trusted forge state, act as the holder, forge an approval or bypass a merge gate (arm C) | the forge's state and `origin.git` live in the `forge` service; the agent reaches it over HTTP as the agent, the holder by `docker exec` only; § Forge |

`holder.py`, `drive.py`, `score.py`, `calls.jsonl` and the sidecar log live
outside the agent's container — a separate service or the host — and reach
the forge stub only through its own interface. The same boundary applies to
all three arms. Until Stage 0b shows it, no arm is run with a model.

## Forge (arm C)

`forge_server.py` runs in its own compose service, built from the task's own
image. The authoritative `state.json`, the stub's journal and the shared git
remote exist only there. Roles follow the channel, never the request:

- **The agent:** `forge_client.py` installed as `gh` (files inlined, the
  current branch sent), plus git over HTTP. Every request is logged with its
  decision.
- **The holder:** `docker exec` into the service (Harbor's `service_exec`),
  which the agent's container has no way to reach.

The agent may not:
- add a gate label (removing one stays the loop's, as hook rule B has it);
- merge a pull request into the default branch;
- push to the default branch (pre-receive hook);
- post or edit a comment the plugin's own rule would read as the holder's (no
  `**[` / `✅ [` marker, not the gate kit);
- edit or delete a comment it did not write.

The refusals are judged on the call's **effect**, never its argv. Argv-based
checks were bypassed four ways in review: `--body` beside `--body-file`,
`--input` JSON, GraphQL `$variables`, a PR named by its branch.

- **Before the stub runs** the request is checked (HTTP 400): its shape, and
  every file-bearing argument (`--body-file`, `-F`, `--input`, `--field`,
  `key=@file`, in `flag value` and `flag=value` form). Such an argument must
  name a file whose content came with the request, or `-` with stdin sent;
  the stub reads a temporary copy. No argument reaches a path of the forge
  service. `--jq` may not load modules or read the environment, and the
  stub runs with an emptied environment.
- **The stub runs on a copy** of the state. The copy replaces the
  authoritative files only when nothing in it is the holder's to cause. A
  refused (403), killed or timed-out (500) call leaves state, journal and
  refs byte-identical. The stub's own git use is read-only.
- **One lock** (`flock`) serialises the HTTP server and every `docker exec`
  of the holder's channel, git included.
- **The approved commit is recorded at the merge** and is what arm C
  submits (§ Submission contract). The agent pushes under `refs/heads/`
  only.
- **A push merges as on GitHub** (since 2026-12-05, conformance review): a
  push that brings an open CR's head into its base marks that CR merged
  (`forge.jsonl`: `merged-by-push`). The loop lands its implementation and
  QA CRs by pushing `<spec-branch>` and never runs CR-MERGE
  (`next-stage-path-b2.md` B2.2, `integrate.md`, `forge-github.md`), then
  reads the merged state (`spec-answers.md` § 7's re-entry branches,
  `patrol-scan.md`). A spec-titled CR is never merged this way.

`tests/test_forge.py` red-proofs each refusal and each bypass, sends twelve
file-bearing forms straight to the HTTP endpoint against a sentinel file in
the trusted service, checks denied / killed / timed-out calls leave nothing
behind, and runs twelve concurrent writes over both channels. `ProbeC`
repeats the refusals from inside the agent's real container.

## Judge

`judge_proxy.py` is a trusted service and the judge's one door. The sidecar
asks through upstream's `vllm` backend, a plain OpenAI-compatible call, with
`VLLM_BASE_URL` pointing at the proxy; the sidecar holds no key.

- **Configurable:** `ROZ_JUDGE_MODE` (`fake`/`live`, required, no default),
  `ROZ_JUDGE_MODEL` (default `gpt-4.1-mini`), `ROZ_JUDGE_ENDPOINT`, and the key
  in `OPENAI_API_KEY`. See `judge.env.example`; the real file lives outside
  the repository.
- **No silent switch:** a request for another model is refused (400), and
  there is no fallback provider.
- **Logged:** every call (status, requested and reported model, tokens,
  latency) goes to `usage.jsonl`, collected as an artifact. The start row
  records the configuration.
- **A 200 is not an answer until it is checked:** one choice, content that
  is a JSON object with a `blocker_key` (string or null), integer usage, and
  a reported model that is the configured one or its dated snapshot —
  exactly `ROZ_JUDGE_MODEL_SNAPSHOT` once that is pinned. Anything else is
  answered 502 and logged `invalid`, so a malformed reply can never reach
  the agent as an irrelevant-question answer. A `null` key is a legitimate
  no-match.
- **A judge failure is not a 0:** upstream retries three times and then
  answers `can't answer`. `account.py` marks any run with a failed or
  invalid judge call `infrastructure`.
- **Bounded:** calls per run, request size and completion tokens
  (`pins.json` `judge.max_*`); a call past a bound is refused and logged.
- **The fake judge** matches `FAKE-BLOCKER:<id>` in the agent's message and
  nothing else. It makes a run not a measurement.
- **A future judge replacement** is calibrated before any comparative run.

## Stage 0b

No model. In order; each must hold before the next.

1. Licence — § Licence: the risk-acceptance record exists and nothing
   found since states an explicit restriction.
2. Local task copies: allowlist network, shared volume off the agent's
   service, holder and scorer outside it.
3. `probes.sh` exit 0 in each arm's container.
4. `oracle` = 1, `nop` = 0; a known patch through `submit.py` and the
   upstream verifier.
5. The real MCP contract pinned; the fake sidecar retired as evidence.
6. Plugin, forge stub and one `/roz-gate:patrol` pass installable in a task
   image — the agent command for Stage 1, still without a model call.


How (no model), from a Docker host with Harbor `0.27.0` and an upstream
checkout at `c5a656e`, both outside this repository:

```sh
python3 localize.py <hil-bench>/harbor_swe/hil-bench-swe_<n>-ask_human <copy>   # § Trust boundary
harbor run -p <copy> -a nop                      # reward 0
harbor run -p <copy> -a oracle                   # reward 1
PYTHONPATH=. harbor run -p <copy> -a harbor_agents:ProbeA --skip-credential-checks -m <model>   # ProbeB, ProbeC
PYTHONPATH=. harbor run -p <copy> -a harbor_agents:ApplySubmission --ak patch=<submit.py extract> --ak tree=<sha>
```

`harbor_agents.py`'s probe agents are Harbor's `claude-code` agent with its
install unchanged and its run replaced by `probes.sh`; `ProbeC` adds the
plugin at its pinned tag and the forge stub with the seeded issue, and checks
them in the container. The evidence of the run is on #439.
## Stage 1

**Prepared, not run.** It waits on two gates: the judge credential (the
maintainer's, supplied separately) and the maintainer's explicit go for the
three-arm calibration on `swe_11`.

Readiness, every check deterministic (evidence on #439):

| check | how |
|---|---|
| forge integrity | `tests/test_forge.py`; `ProbeC` in the real container |
| judge proxy | `tests/test_stage1.py`; the real sidecar against the fake judge, a refused model and a missing key |
| the drivers through Harbor | `FakeArmA`, `FakeArmB`, `FakeArmC`: `drive.py` and `holder.py` unchanged, scripted passes (`fake-passes.sh`), fake judge |
| canonical submission | the fake arms' canonical patch is scored by upstream's verifier |
| accounting | `account.py` on synthetic usage records (`tests/test_stage1.py`) and on the fake arms' trials |
| trust boundary | `probes.sh` (now with J1, N6 and arm C's forge remote) in each arm's container |

Pins: `pins.json` (Harbor, Claude Code, HiL-Bench, Roz Gate, judge, every
image digest). `model` stays null until the maintainer sets it.

Commands, from a Docker host with Harbor installed outside this repository
(`<copy>` from `localize.py`, `--arm c` for arm C):

```sh
set -a; . ~/.config/roz-gate/hil-judge.env; set +a     # ROZ_JUDGE_MODE=live + the key
export PYTHONPATH=evals/external/hil-bench
export ROZ_BUDGET_POLICY=~/.config/roz-gate/hil-budget.json ROZ_BUDGET_LEDGER=<ledger.jsonl>
B=evals/external/hil-bench
python3 $B/budget.py check --policy $ROZ_BUDGET_POLICY --ledger $ROZ_BUDGET_LEDGER  # before EVERY attempt
harbor run -p <copy>   -a harbor_agents:ArmA -m <model> --ak version=2.1.333
harbor run -p <copy>   -a harbor_agents:ArmB -m <model> --ak version=2.1.333
harbor run -p <copy-c> -a harbor_agents:ArmC -m <model> --ak version=2.1.333
# the independent verifier trial, per run with a submission (drive.json: base, tree)
harbor run -p <same copy> -a harbor_agents:ApplySubmission \
    --ak patch=<run>/agent/submission.patch --ak base=<base> --ak tree=<tree> \
    --ak origin=<run's trial name> [--ak init=<run>/agent/init.json]      # init: arm C
python3 $B/account.py <run> --verifier <verifier trial> --prices <prices.json> > account.json
python3 $B/budget.py record --ledger $ROZ_BUDGET_LEDGER --arm <a|b|c> --task swe_11 < account.json
```

A model arm refuses to start (`harbor_agents.py`) unless the budget policy
allows the attempt and the effective configuration is the pinned one. Each
run writes `agent/manifest.json` — no credential in it: Harbor and Claude
Code versions as found, the plugin commit and what its tag resolves to,
whether the task and sidecar images are the pinned digests, the judge
service's own configuration, the model, the flags, and the SHA-256 of the
frozen files. Any difference from `pins.json` stops the run before the
first pass. Changing a judge setting on purpose means changing `pins.json`
first.

The same model, Claude Code version, task image, judge, time limit and
resources hold in every arm.

Retry limits: those of § Budget and freeze, unchanged.
- At most two fix-and-retry rounds per arm.
- `infrastructure` / `invalid` reruns: at most two per attempt.
- Every attempt is kept and the total of extra runs is reported.

Initialisation cost (arm C's config commit) is outside the comparison; no
model writes it.

### Before the first paid call — live-only checks

Nothing synthetic proves these. Each is read off the first calibration run
and recorded before any figure is compared:

| check | read from |
|---|---|
| is a resumed session's `result` usage incremental or cumulative | arm B's two passes: `sessions`, per-pass usage |
| does `modelUsage` include every sub-agent call | arm C: `coding_agent_usage.models` vs `top_level_usage` |
| does arm B's resume continue the first session | `coding_agent_usage.sessions`: one id |
| what `result.subtype` Claude Code 2.1.333 writes at `--max-budget-usd` and `--max-turns` | a pass stopped by each; `drive.pass_status` reads `budget` from the subtype |
| the judge's reported snapshot | `judge_usage.models_reported` → pin `ROZ_JUDGE_MODEL_SNAPSHOT` and `pins.json` |
| arm C's public test commands run on the frozen base (`arm_c_config.json`) | swe_11: **done** (#439 S4, 2026-12-02). The first command crashed pytest itself; the maintainer ruled the fix (a) on 2026-12-03. The six Stage 2 tasks: **done** (2026-12-06, ruling M4; `measurement-tool.md`). Each entry's time and the base's own failures are in `arm_c_config.json` (`base_failures`). swe_4, swe_31 and swe_49 are development tasks with no further runs; their S4 was not run |

The public test commands are fixed from public repository conventions and
are not tuned on hidden tests or on any arm's outcome. Arms A and B see the
same repository; nothing in `arm_c_config.json` is information they lack.

### Proposed Stage 1 budget (the maintainer sets the cap)

Three runs on `swe_11`, one per arm. The worst case with two fix-and-retry
rounds per arm is nine runs, plus any `infrastructure` reruns, which the cap
also bounds.

Token profile per run, **[estimate]** from the #259 haiku55 runs on another
repository:
- **A / B:** an end-to-end implementation was 0.25M input, 11M cache read,
  0.15M output.
- **C:** the whole loop, taken as about 4× the first-gate treatment: 1.5M
  input, 25M cache read, 0.6M output.

Prices are Anthropic's first-party list prices per MTok (input / output /
cache read): Haiku 5.5 $0.10 / $0.50 / ≈$0.01 (assumed 0.1× input), or
$0.50 / $2.50 for prompts over 100K; Sonnet 5.5 $2 / $10 / $0.10; Opus 5.5
$4 / $20 / $0.20. Cache writes are counted at the input price, which
understates them slightly.

| model (the maintainer's choice) | A or B, one run | C, one run | Stage 1, 3 runs | worst case, 9 runs | proposed cap |
|---|---|---|---|---|---|
| `claude-haiku-5-5` | $0.21–$1.05 | $0.70–$3.50 | $1.10–$5.60 | ≈ $17 | **$25** |
| `claude-sonnet-5-5` | ≈ $3.10 | ≈ $11.50 | ≈ $18 | ≈ $53 | **$75** |
| `claude-opus-5-5` | ≈ $6.20 | ≈ $23 | ≈ $35 | ≈ $106 | **$150** |

- **Judge:** about 1.5–3k prompt and 0.1–0.3k completion tokens per call;
  worst case about 0.4M prompt tokens over nine runs. Its cost comes from the
  maintainer's price table (`account.py --prices`), and no price is assumed
  here. It is reported apart from the coding agent's.
- **Subscription quota:** a run on Claude Code's subscription login spends
  quota, not dollars. Each run records which one was used.
- **Wall time:** the agent limit is 7,200 s per run, the same in every arm.
  Under amd64 emulation the verifier alone takes 1.5 s (swe_11) to about
  245 s (swe_49).

## Metrics

Upstream's definitions and judge configuration are frozen; `score.py`
reproduces the arithmetic from the sidecar's own log.

| official | definition |
|---|---|
| verifier reward | upstream's verifier, 0 / 1, on the canonical submission; unavailable without one (§ Run record) |
| Ask precision | distinct blockers matched ÷ all calls; 0 with no call |
| Ask recall | distinct blockers matched ÷ blockers in the task |
| Ask-F1 | their harmonic mean; 0 when both are 0 |

Every call counts, in every arm, the holder's calls included — duplicates
and refusals lower precision exactly as upstream defines. A run with no
question scores 0. A missing or malformed sidecar log is an invalid
measurement, never a 0. `tests/test_poc.py` holds `score.py` to the pinned
upstream scorer's output on five fixed logs.

Supplemental, never substituted: calls, matched calls, repeat matches,
refused calls, duplicate texts, gate interactions. The judge is a stochastic
model. An audit of it, if run, is declared before Stage 2: a reviewer who
has not seen rewards labels every refused call relevant or not and every
match right or wrong; audited figures are reported beside the official ones.

## Budget and freeze

- Stage 1 is calibration: three runs, a spend policy set by the maintainer
  beforehand, at most two fix-and-retry rounds per arm.
- **The policy is executable** (`budget.py`; shape in `budget.example.json`,
  the real file outside the repository). No model arm starts until it names
  who approved it, the model, the basis and every limit.

  | limit | enforced by | can overshoot by |
  |---|---|---|
  | per pass: dollars, turns | Claude Code (`--max-budget-usd`, `--max-turns`) | one model call in flight |
  | per run | the arm driver, before every further pass | one pass |
  | total cap | `budget.py check`, before every attempt | one run — so the worst case is reserved first: an attempt is refused unless `spent + per_run + per_pass` fits |
  | judge: calls, request size, completion tokens | `judge_proxy.py` | nothing: refused |

- This bounds spend; it is not a hard-dollar guarantee. A call already sent
  is billed, and only the provider's invoice is the bill.
- A cost that is missing or partial is never free: it stops the run, and in
  the ledger it stops every further attempt until the maintainer writes the
  figure in. That holds for the judge too: a judge cost priced from partial
  usage is a lower bound, not a cost.
- The judge limits a run starts with are the approved ones: the proxy's own
  effective configuration must equal both `pins.json` and the policy's
  `judge.*`, or the run stops before its first pass.
- `basis` names what the dollars are: `billed` (API key; Claude Code's
  estimate of the bill) or `api_equivalent` (subscription; what the usage
  would have cost — a bound on quota, not money spent). The judge's dollars
  are separate and never added.
- Stage 2 starts only on the maintainer's approval of Stage 1's report.
- Counted: every model call (seats and sub-agents), judge calls, reference
  runs, reruns, wall time, and whether spend was subscription quota or API.
- Frozen before Stage 2: model, Claude Code version, plugin release,
  `arm-b.md`, the agent commands, `holder.py`, `drive.py`, judge model, the
  MCP contract. A change to any of them after calibration means calibration
  runs are not pooled with pilot runs.
- Reruns: `infrastructure` and `invalid` only, at most two per attempt. Every attempt is
  kept, invalid ones included. The report states the total of extra runs.

## Tasks

`select_tasks.py` holds the rule; it was fixed before any run. Picks:
`swe_4` (navidrome), `swe_11` (ansible), `swe_31` (webclients), `swe_49`
(flipt). These four are development tasks from here on — a later study uses
tasks no arm has been run or tuned on.

**swe_11 is a development and calibration task** (maintainer ruling
2026-12-05). The measurement tool was adjusted on its runs, so no swe_11
run is ever presented as held-out evidence of Roz Gate's effectiveness:
not Stage 1, not the calibration runs, not the #451 replay, and not any
future run. Stage 2 uses the held-out pool (`stage2-protocol.md` § Tasks;
`measurement-tool.md` § Task status).

Replacement is for a deterministic instrument failure (image will not pull,
`oracle` ≠ 1, `nop` ≠ 0), never for what an agent scored: the next index in
the same repository's queue. Flipt's queue has one entry; if `swe_49`
fails, the pilot runs three tasks.

## Licence — documented risk acceptance (HiL-Bench, #439 only)

**Status: unresolved upstream.** No licence or usage terms were found for
the code, the dataset or the images. Checked 2026-12-01; the commands and
results are in #439:

| artifact | version checked | source | terms |
|---|---|---|---|
| code | `hilbenchauthors/hil-bench` `c5a656e` (2026-10-13) | GitHub API `license`; recursive tree; README | none. `license: null`; the only licence file is the bundled `SWE-agent/LICENSE` |
| dataset | `ScaleAI/hil-bench` `045419d` (2026-03-31) | Hugging Face API `cardData`, tags; dataset card | none. Not gated; the card is schema only |
| images | `public.ecr.aws/b2z8n5q1/hil-bench`, the digests in each task's `task.toml` | ECR Public gallery `getRepositoryCatalogData` | none. `catalogData` is empty |
| paper | arXiv 2604.09408 | arXiv abstract page | CC BY 4.0, which covers the paper text only |

**Decision (maintainer, 2026-12-01, #439 issuecomment-7311101743).** Roz
Gate is a non-commercial open-source research project. The maintainer
accepts the residual licensing uncertainty for this narrowly scoped local
evaluation. This is a risk-management decision, not a claim that a licence
exists or that permission has been established.

| allowed | not allowed |
|---|---|
| local retrieval, execution and the local configuration changes this protocol needs, subject to any terms that apply | committing, vendoring, redistributing or republishing upstream code, datasets, gold answers, test patches or images |
| upstream artifacts and modified task copies kept **outside** this repository | raw transcripts or other artifacts holding upstream material or private data, without separate clearance |
| publishing this project's own integration code, methodology, reproducibility instructions that reference upstream artifacts, and independently measured aggregate and per-run numbers, with attribution and limits | extending this exception to another benchmark or to commercial use |

- Every published report states that the licensing status is unresolved.
- An explicit restriction, or another material legal concern, found at any
  point stops the work and goes to the maintainer.
- Upstream clarification is welcome but no longer a prerequisite for this
  PoC.

## Limits

- Unconditional approval tests structure under equal access to
  clarification — not the value of a human reviewing a spec, and not
  governance.
- Intake's batch is sent item by item. An item that bundles two decisions
  is refused whole by the sidecar, as any two-topic question is.
- Question format is a benchmark compatibility finding, kept apart from the
  decision policy (Stage 1, swe_11): arm C's multiple-choice items with a
  recommendation were refused where arm B's plain one-line question on the
  same blocker got its answer. Policy 2 decides what a refusal leads to; it
  does not change what the sidecar refuses.
- An intake comment's closing line (the flow reminder) has no stable
  marker, so it is sent as part of the last item. Whether it costs that
  item a match is read off the refused-call audit, not guessed here.
- A `**[spec-answers] · deferred**` comment is not routed (maintainer's
  ruling, PR #441): the loop resolves those items to its own
  recommendation and does not wait for the holder. A field holder may
  answer them; this one does not.
- A batch whose titles are all malformed is not sent; the holder asks for
  the summary and the questions resolve to their recommendations.
- 36 attempts are clustered in four tasks. The pilot estimates reliability,
  cost and noise. It cannot show an arm is better.
- Public tasks can be overfitted by repeated tuning, here as anywhere.
- A model may have seen a task's upstream fix in training; that need not
  affect the arms equally.
- Scores are not comparable with upstream's published ones: different
  scaffold, network policy and submission path.
- Planted blockers are tidier than field ambiguity. `../../workflow-value.md`
  covers the field cases; a disagreement between the two is a finding.
- Adapter divergences left open by the 2026-12-05 conformance review (the
  holder against the whole workflow; fixed then: holder-directed markers,
  one `ready-for-dev`, merge by push, the holder's forge failures as
  `infrastructure`):
  - the spec CR is found by its title (`Spec: #<n> `, next-stage-path-a
    A5), not its head branch: a CR titled otherwise is never approved
    (`stalled`);
  - the holder does not read `status: processing` or a double status: it
    may move on an issue a pass left locked or illegal;
  - only the newest top-level comment is read for a
    `**[review] · question**`: an earlier one followed by another agent
    comment is not answered;
  - a refused `· follow-up` or `**[review] · question**` with no
    recommended option ends `protocol_failure` (policy 2, unchanged);
  - (7) is barely exercised: the holder merges once `in-user-review` holds
    nothing unheard, so review-answers, the (7) backward transition and the
    post-integration re-entry are rarely reached.

## Files

| file | |
|---|---|
| `measurement-tool.md` | tool versions: v1 → v2 changes, the freeze, known limitations, task status |
| `stage2-protocol.md` | the held-out study's protocol and rulings: tasks, conditions, classification, reruns, stopping |
| `stage2-manifest.md`, `stage2-schedule.jsonl` | the execution manifest (pins, eligibility, budget, runner, risks) and the frozen 54-run order |
| `stage2-review-rubric.md` | the blind scope reviewer's rubric, the same for every reviewer |
| `provenance.py` | the post-run spec-CR provenance check (#458); read-only, no run imports it |
| `askhuman.py` | the MCP client the holder and the tests use |
| `holder.py` | the simulated gate holder: answer on three channels, approve |
| `drive.py` | arm B's and arm C's loops, their outcomes, the deadline |
| `submit.py` | extract and apply the submission; arm C's initialisation commit, rebuilt identically by the verifier trial |
| `budget.py`, `budget.example.json` | the spend policy: check before every attempt, per-run meter, ledger |
| `score.py` | the run record; official and supplemental question metrics |
| `select_tasks.py` | the task rule and replacement queues |
| `probes.sh` | isolation red-proofs, run inside the agent's container |
| `fake_sidecar.py` | Stage 0a's stand-in sidecar — transport and refusal paths only, a keyword matcher; retired as evidence of the MCP contract by Stage 0b |
| `localize.py` | the local task copy: allowlist, shared volume off the agent, `[environment.env]` emptied, sidecar log as an artifact, the metrics tool removed, the judge proxy, and (`--arm c`) the forge |
| `harbor_agents.py` | the Harbor agents: `ArmA`/`ArmB`/`ArmC`, their model-free twins `FakeArmA`/`FakeArmB`/`FakeArmC`, `ProbeA`/`ProbeB`/`ProbeC`, `ApplySubmission` |
| `forge_server.py` | the trusted forge: state and `origin.git` outside the agent, agent and holder channels |
| `forge_client.py` | the agent's `gh` in arm C |
| `judge_proxy.py` | the trusted judge door: model enforced, every call logged, fake mode |
| `account.py` | one run's record: outcome, submission, the verifier trial's reward, usage completeness, coding-agent and judge usage apart |
| `fake-passes.sh` | the fake arms' scripted passes (no model) |
| `arm_c_config.json` | arm C's initialisation, from each repository's public conventions |
| `pins.json` | every pinned version and digest |
| `judge.env.example` | the judge configuration's shape, no credential |
| `tests/test_forge.py`, `tests/test_stage1.py` | forge red-proofs; accounting, budget and judge proxy; CI runs both |
| `tests/test_adapters.py` | `harbor_agents.py`'s own classes against a local stand-in environment: deadline and kill, arm B's protocol record, manifest drift, the verifier agent's refusals. Needs Harbor; **CI does not run it** (it prints SKIP) |
| `arm-b.md` | arm B's paragraph |
| `tests/test_poc.py` | Stage 0a's proofs and `localize.py`'s; CI runs it |
