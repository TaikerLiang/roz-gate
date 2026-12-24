# Live-preflight proposal (#479, PR 4)

A proposal, not an approval. The network probes (§ 4) ran on the
maintainer's go of 2026-12-19, as TCP handshakes only; the live smoke calls
of 2026-12-20 and what the maintainer accepted after them are in § 10. It
sets out:

- what the model-free preparation showed;
- what still has to be built;
- the values proposed for the `null`s in `manifest.json` and `limits.json`;
- the live calls that would confirm the rest.

Every item marked **ruling** is the maintainer's. Each one needs its own
approval: approving one approves nothing else. The same goes for the
network probes (§ 4) and the live preflight (§ 6).

Docker work followed `AGENTS.md`:

- one build or pull at a time;
- `df -h /System/Volumes/Data` before and after each one;
- the 30 GiB floor;
- no prune;
- containers named `spec479-*` and removed by name.

Every docker command is in the host log
`~/.cache/roz-gate-research/479/docker-log.txt`. Free space has stayed at
208–209 GiB throughout.

## 1. What the model-free preparation showed

| check | result |
|---|---|
| images built with no network (`containers/`) | evaluator `sha256:53f8eaed…` (linux/arm64, platform manifest `f9f60e2d…`, 290 MB); candidates 013 `sha256:e71e8cfe…` (platform `c774db90…`), 005 `sha256:d4ff1b1c…` (`43171598…`), 020 `sha256:152cbdad…` (`10af7ad0…`), linux/amd64, 4.36 GB each |
| each candidate's base | the task's prepared image (#464), checked by id before the build. The base's layers are an exact prefix of the candidate's, with exactly one layer more (`/usr/local/bin/claude`, 0755). The config is unchanged |
| CLIs run in the images | `claude --version` gives `2.1.346 (Claude Code)` as uid 1000 in all three candidates, called by name (so `/usr/local/bin` is on the path). `codex --version` gives `codex-cli 0.46.0` as uid 1000 in `/work`. `egress.py --help` runs |
| the starting repository | `native.WALK` and `native.GIT` ran in each task image as uid 1000 with `--network none` and found 0 problems against the pinned starter. The native commits are 013 `98a70253…`, 005 `a1ccc287…` and 020 `19c5f8d9…`. This also shows `git` and `python3` are in every task image |
| upstream's preflight scripts | `/opt/sweclar/preflight.py` (and `web_preflight.py` where present) in the images match the upstream pin's hashes (`~/.cache/roz-gate-research/479/parity/`) |
| codex's own help (0.46.0, in the image, `--network none`) | `codex exec` documents `-m`, `-s`, `-c`, `--output-schema` and a stdin prompt. No credential variable is documented. `codex login --with-api-key` reads a key from stdin and stores it (§ 3) |
| end to end on scripted CLIs | `spec_eval.main()`: generate, judge, a re-judgment, ledger, history, export and report over an invented approved manifest. `sandbox.Docker` is patched to `sandbox.Local` (`tests/test_e2e.py`) |

`HOME` differs by image: `/home/ubuntu` (013, 020) and `/tmp` (005). Each
task's environment is the task's own, so this is noted, not changed.

## 2. Images and how to pin them

A rebuild from the same context keeps every layer and the platform manifest,
but not the image id. BuildKit adds a provenance attestation with its own
timestamp to the index. Three builds of the evaluator gave the ids
`c0290507…`, `f1faec7c…` and `53f8eaed…`. The manifest names images by id
(`sandbox.pinned`), so an id that changes on every build cannot be pinned.

**Proposed (ruling)**:

1. Rebuild every image with `--provenance=false --sbom=false`.
2. Fix the mtimes of the context's files before the build (`touch -t
   200001010000`), so a fresh context gives the same layers.
3. Build each image twice. The id must come out the same both times. Record
   the id and the platform manifest digest in the log.
4. Pin by that id in `containers.candidate.images` and
   `containers.evaluator.image`.

If the id still moves, the fallback (also a ruling) is to pin the platform
manifest digest and have `sandbox` resolve and check it before `create`.
That would be a code change with its own tests. The current images are not
proposed for pinning, and they would be removed by id once replaced.

## 3. Proposed `containers` values

| key | proposed | basis, and what is still open |
|---|---|---|
| `candidate.images` | `{SWECLAR-013, -005, -020: <id from § 2>}` | § 2 |
| `candidate.cli` | `["claude"]` | ran by name in all three images |
| `candidate.extra_args` | `["--dangerously-skip-permissions"]` | `claude -p` must write `specification/` with no one to approve the tool calls. The container is the sandbox, and the run is uid 1000, not root. To be confirmed at live call L1 |
| `evaluator.image` | `<id from § 2>` | § 2 |
| `evaluator.cli` | `["codex"]` | ran by name |
| `candidate.network`, `evaluator.network` | `spec479-outside`: one user-defined bridge network, created once by name, which the doors use to get out | the containers themselves are on internal networks the driver makes per container (§ 5) |
| `candidate.allow` | `["api.anthropic.com:443"]` | the probes (§ 4). Whether `claude` needs any other host (telemetry, updates) shows at L1: a refused host is logged by the door, and is a **ruling** to add, never added by default |
| `evaluator.allow` | `["api.openai.com:443"]` | the same, at L5 |
| `candidate.credential_env` | a variable name the maintainer chooses (for example `ANTHROPIC_API_KEY`) | Passed by name only (`docker exec -e NAME`). Its value is never written, logged or put in a command line. **Ruling**: which credential, and the name |
| `evaluator.credential_env` | **open** | codex 0.46.0 documents no credential variable for `exec`. The documented path, `codex login --with-api-key` on stdin, stores the key in the container's `$HOME/.codex`, where the evaluator model's own shell could read it. **Ruling**, between (a) a variable that L5 shows `codex exec` honours, passed by name like the candidate's, and (b) a `login` from stdin inside each disposable evaluator container, with `-s read-only` and the file removed with the container. I recommend (a) if L5 shows it works; otherwise the choice is yours |

## 4. Network probes (4c): run 2026-12-19, model-free

These ran on the maintainer's go, as TCP handshakes and the proxy's status
line only. No TLS data was sent, no HTTP request went to an API host, and no
credential was used. They ran twice: by hand, then through the driver's own
`sandbox.Docker` and each CLI's `docker exec` line. The results are in README
§ Network allow-list and § Verifiable only with a real container. The raw
JSON is in `~/.cache/roz-gate-research/479/probes/`, and every docker
command is in the log. In short:

- **Positive control held.** A container on the default bridge reached
  `example.com:443`, both API hosts, `1.1.1.1:53` and the host's stand-in,
  so the negatives below are PASS, not INCONCLUSIVE.
- **Allow-lists are exact.** The candidate's door opens a tunnel to
  `api.anthropic.com:443` only, and the evaluator's to `api.openai.com:443`
  only. Each refuses the other's host, `example.com`, other ports, IP
  literals, a trailing dot and subdomains.
- **No other route.** No direct route exists: by name, by IP, or to the
  host's gateway. The forge is reachable only through arm C's forge door.
- **Clean containers.** There are no bind mounts. uid is 1000, and the
  hostname is the container id. The only variables are the image's own and
  the two proxy variables.
- **DNS is recorded as found.** Docker's resolver answers only for the
  network's own containers and fails every other name. A reverse lookup of
  a container's address gives its name, so run containers are now named by
  `sandbox.opaque()`.
- **Container-only items.** These were also checked:
  - `docker rm -f` ended an exec'd process tree in 0.1 s.
  - `docker cp` modes were checked in and out; `put_file` was fixed to make
    what it puts readable.
  - `docker exec` exits 1 both for a missing path and for a gone or stopped
    container, so `get` was fixed to read the probe's printed answer.
  - uid 1000 cannot open `/public_tests`, `/private` or the root-only
    `/opt/sweclar` files.
  - `native.check` passed through `sandbox.Docker` on task 013.

Leftovers: none. Free space stayed at 200 GiB throughout.

## 5. Built after the probes

The rest is in `sandbox.py`, `spec_eval.py` and `drive_c.py`, with tests:

- **Per-container network and doors.** `sandbox.Docker(..., egress=...)`
  makes, per container:
  - an internal network;
  - an `egress` door with the role's allow-list;
  - on request (`forward`), a `forge` door that relays to one host port.

  Each is checked by `docker inspect`: image, user, no mount, exactly its
  networks, and its name on the internal one. Everything is removed by name
  in `stop`, even after a failed check.
- **Proxy on the CLI line.** `Docker.cli` adds `HTTPS_PROXY` and `NO_PROXY`
  to each CLI's `docker exec` line.
- **Doors for every container.** `spec_eval` gives every live container
  (candidate, run evaluator, judge) its doors from the manifest (`network`,
  `allow`). Run containers get opaque names.
- **Arm C's forge address.** It is `forge:8080` (`Docker.forward`), not
  `host.docker.internal`.

## 6. Proposed limits (`limits.json` nulls)

These are worst cases from `ledger.worst_case`. Each pilot aggregate is set
to the schedule's own worst case, so it never stops a run that the per-run
limits allow. It only stops what nothing else bounds: a run started again,
or judgments beyond one per run plus headroom.

| limit | proposed | why |
|---|---|---|
| `process_timeout_seconds` | 900 | one CLI call (a candidate pass or a role reply) |
| `run_wall_seconds` | 3600 | one run, arm C's rounds included |
| `client_questions_per_run` | 8 | — |
| `supervisor_revisions_per_reply` | 2 | — |
| `arm_b_turns_per_run` | 10 | 8 questions, the first turn and the last |
| `arm_c_rounds_per_run` | 10 | the same bound for C |
| `judgment_timeout_seconds` | 900 | — |
| `pilot_candidate_calls` | 66 | A and O: 3 × 1 each; B and C: 3 × 10 each |
| `pilot_evaluator_calls` | 288 | B and C: 6 runs × 8 questions × 2 calls × 3 attempts |
| `pilot_judgments` | 15 | 12, plus 3 for judgments ended by infrastructure |
| `pilot_wall_seconds` | 57600 | 12 × 3605 + 15 × 905 = 56835 (each with `proc.GRACE`, 5 s), rounded up to 16 h |
| `pilot_candidate_cost_usd` | 100 | the CLI's own estimate, compared after the fact. **Ruling**: a figure, or `not_enforced` on a subscription |
| `pilot_evaluator_tokens` | 11000000 | T1 showed codex reports input and output tokens: the worst case below, rounded up. **Ruling**: confirmed with its cost |

**Revision 5** (the maintainer's ruling of 2026-12-20, after attempt 1):
`process_timeout_seconds` 1800, `run_wall_seconds` 7200,
`arm_c_rounds_per_run` 14; nothing else changed. In attempt 1 arm C's
spec-refinement pass took 798 s of the 900 s call limit, and six passes took
23 min of the 60 min run limit before the remaining spec-review and gate
passes. The `pilot_*` aggregates are kept, so they are no longer the
12-run worst case: that is now 78 candidate calls (A and O 3 × 1 each, B
3 × 10, C 3 × 14) and 12 × 7205 + 15 × 905 = 100,035 s. They still cover
the SWECLAR-020 block the rerun is limited to: 1 + 10 + 14 + 1 = 26
candidate calls, 2 × 48 = 96 evaluator calls, and 4 × 7205 + 7 × 905 =
35,155 s with three judgments of headroom. Neither the evaluator calls nor
the tokens depend on these three limits.

### The evaluator's tokens (`pilot_evaluator_tokens`)

The ledger counts `input_tokens + output_tokens` of every Client, Supervisor
and Judge call. codex reports no cost, so the evaluator's cost is these
tokens × the maintainer's price per token, stated as such, never a figure
codex gave. The worst case is the 288 evaluator calls and 15 judgments the
limits above allow, each one model turn (T1 took one), with these
assumptions:

- prompt sizes measured from the pinned upstream texts and each task's
  context (characters, role prompt + JSON payload with an empty
  conversation): Client 21,261 / 30,713 / 63,426 and Supervisor 22,849 /
  32,244 / 65,004 for 013 / 005 / 020; the Judge's prompt without the
  specification 7,971 / 9,981 / 25,693;
- 3 characters a token (prose is nearer 4: this errs high);
- per question q (1 to 8) each prompt grows by the conversation so far,
  (q − 1) × 9,000 characters (a candidate message of 6,000 and a reply of
  3,000), and carries 12,000 more for the current message, the previous
  draft and the instruction;
- codex's own input per call: 5,461 tokens (T1's whole input, for an
  87-character prompt); output 2,000 tokens a role call and 4,000 a
  judgment, reasoning included;
- a specification of up to 100,000 characters per judgment, every
  judgment priced at the largest task (020).

| part | arithmetic | tokens |
|---|---|---|
| one run's role input, task t | 3 attempts × Σq=1..8 [(client_t + supervisor_t) + 2 × ((q−1) × 9,000 + 12,000)] chars | 013: 3,146,640; 005: 3,598,968; 020: 5,170,320 chars |
| role input, 6 runs (B and C) | 2 × (3,146,640 + 3,598,968 + 5,170,320) = 23,831,856 chars ÷ 3 | 7,943,952 |
| codex's own input and the output | 288 × (5,461 + 2,000) | 2,148,768 |
| judgments | 15 × ((25,693 + 100,000) ÷ 3 + 5,461 + 4,000) | 770,380 |
| **total** | | **10,863,100**, proposed as 11,000,000 |

It is a worst case only if each codex call takes one model turn. A call
that runs tools sends its context again for every turn, and nothing bounds
the number of turns. In practice, far fewer than 8 questions × 3 attempts
are expected.

## 7. The live preflight: about 12 calls, needs its own approval

Each call is made in the pilot's own containers on the networks from § 4,
with records under `~/.cache/roz-gate-research/479/preflight/`. No
credential value goes in any record, and no task's ground truth goes in a
prompt.

| call | what | settles |
|---|---|---|
| L1 | `claude -p --model claude-opus-5-5` in candidate-013, uid 1000, `extra_args`, asked to write one file under `specification/` | that the model is selected; that `system/init` reports exactly the requested id; usage and `total_cost_usd`; that writing works unattended; and, read by `native.changed` afterwards, whether a call leaves anything else in the workspace (§ 8) |
| L2 | `--resume` of L1's session in a second `docker exec` | the session id is kept across execs (arm B) |
| L3 | `--plugin-dir` with the plugin, asked to dispatch one sub-agent | the plugin loads; the real shape of a dispatch (`subagent_type`); which models assistant events and `modelUsage` name (a helper model there would end every call as `model_mismatch`) |
| L4 | a call cut by `docker rm -f` after a few seconds | no process survives; the record says `timeout` |
| L5 | `codex exec --json -m <id>` with the draft schema, then the review schema | the event schema (blocker 1); whether a model is reported; usage; the `-o` file in `/work`; and, under (a) of § 3, whether a credential variable is honoured |
| L6 | `codex exec resume` of L5 | resume keeps `-m`, `-s`, `-o` and `--json`, and the session id |
| L7 | one judgment's codex call on an invented run | the Judge's schema and record end to end |
| L8, L9 | each CLI with an invalid credential | the wording of an authentication failure (the `AUTH` patterns are guesses) |
| L10–L12 | headroom for one repeat each of L1, L5 and L7 | — |

Cost is small (a dozen short calls). It is reported per call with its
telemetry class, and "unobserved" where a figure is not reported.

## 8. Questions only a live call answers

- **Does a pass leave files beyond `specification/`?** For A, B and O,
  `native.changed` excludes `.git`. Any other change in the workspace, a
  `__pycache__/` or `.pytest_cache/` from running the starter, or a
  directory the CLI makes in its working directory, ends the run as
  `boundary_violation` (`workspace_changed`). L1 shows what a plain call
  leaves. **Ruling**, if it leaves anything: keep the rule strict, or name
  the paths that are excluded and declare that difference.
- **Does `git status` in arm C count?** It rewrites `.git/index` stat data.
  Arm C's check is on refs and the forge, not the index, so I expect no
  effect. L3 will show it.

## 9. Blockers (settled 2026-12-20, § 10)

1. **The `codex exec --json` event schema**: as `parse_events` assumes (S2b,
   T1).
2. **The GPT-6 Sol model id**: `gpt-6-sol` (S2b, T1).

## 10. Live smoke results and what was accepted (2026-12-20)

Records under `~/.cache/roz-gate-research/479/preflight/{s1,s2,s2b,t1,t2}/`;
no credential value in any of them.

- **S1**: `claude -p` in candidate 013's image wrote the file asked for;
  `claude-opus-5-5`.
- **S2**: `codex exec -m gpt-6-sol` with the key as `OPENAI_API_KEY`: 401
  Unauthorized, reported in the `error` and `turn.failed` events. codex
  0.46.0 `exec` ignores that name; the evaluator's credential is
  `CODEX_API_KEY` (§ 3, option (a)). The adapter now classifies such a 401
  as `auth`.
- **S2b**: the same with `CODEX_API_KEY`: succeeded. The events are as
  `parse_events` assumes, and none names a model.
- **T1**: S2b with the session's rollout file copied out: its `turn_context`
  payload (keys `approval_policy, cwd, model, sandbox_policy, summary`) gave
  `gpt-6-sol`, so the evaluator's model is measured. Usage 5461 in / 15 out;
  no reasoning-token or cost figure.
- **T2**: `claude -p --dangerously-skip-permissions` in 013's native
  `/workspace`: `native.check` [] before; afterwards
  `native.changed(…, ("specification",))` = [] and `git status` shows only
  `?? specification/`. claude writes only `$HOME/.claude`,
  `/tmp/claude-1000` and `/tmp/cc-socks`.
- **§ 8**: a pass leaves nothing beyond `specification/`. The rule stays
  strict, with no excluded path.
- **Refused hosts**: the candidate's door refused `downloads.claude.ai:443`
  and `http-intake.logs.us5.datadoghq.com:443`, and the call went through.
  They stay refused.

The maintainer accepted the container configuration of § 3 (images pinned
as in § 2, built twice to one id each), the allow-lists, the credential
names `ANTHROPIC_API_KEY` and `CODEX_API_KEY`, `--dangerously-skip-permissions`
for claude in the container, and the limits of § 6, subject to the
evaluator's usage and cost (`pilot_evaluator_tokens`). The execution freeze
and the limits wait for the maintainer's `approved_by`.
