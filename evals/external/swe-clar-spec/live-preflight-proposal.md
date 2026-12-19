# Live-preflight proposal (#479, PR 4)

A proposal, not an approval. Nothing in it has been run against a model or
the network. It sets out:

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
| `candidate.network`, `evaluator.network` | `spec479-candidate`, `spec479-evaluator`: internal docker networks, each with an `egress.py` container as its one door | § 4 and § 5. Not built yet |
| `candidate.credential_env` | a variable name the maintainer chooses (for example `ANTHROPIC_API_KEY`) | Passed by name only (`docker exec -e NAME`). Its value is never written, logged or put in a command line. **Ruling**: which credential, and the name |
| `evaluator.credential_env` | **open** | codex 0.46.0 documents no credential variable for `exec`. The documented path, `codex login --with-api-key` on stdin, stores the key in the container's `$HOME/.codex`, where the evaluator model's own shell could read it. **Ruling**, between (a) a variable that L5 shows `codex exec` honours, passed by name like the candidate's, and (b) a `login` from stdin inside each disposable evaluator container, with `-s read-only` and the file removed with the container. I recommend (a) if L5 shows it works; otherwise the choice is yours |

## 4. Network probes (4c), model-free, not run: needs its own go

The allow-list proxy exists and is tested on loopback (`tests/test_egress.py`).
What Docker does around it is unproven. The probes create two internal
networks and one `egress.py` container each, then start a candidate
container and an evaluator container on them. Every probe has a positive and
a negative control:

| probe | positive | negative |
|---|---|---|
| reach through the door | `CONNECT api.anthropic.com:443` through the proxy opens (TCP only, no request sent) | `CONNECT example.com:443`, another port, an IP literal: `403` |
| no other route | none | a direct TCP connect to `api.anthropic.com:443` and to `1.1.1.1:53`, and a DNS lookup, all fail from the internal network |
| the forge | a `--forward` port reaches a loopback stand-in on the host | another host port, and `host.docker.internal` directly: no connection |
| mounts | none | `/proc/self/mountinfo` in both container kinds lists no bind mount of a host path |
| identity | hostname and `env` read back | no variable beyond the image's own. No credential, run id, arm or host user name anywhere in `env`, the hostname, argv or `/work` |
| clean-up | every `spec479-*` container and network is removed by name | none left (`docker ps -a`, `docker network ls`) |

## 5. Not yet built (model-free, before any live run)

The probes in § 4 settle the mechanism. Then, with tests:

- **The proxy is not wired in.** No `HTTPS_PROXY`/`HTTP_PROXY`/`NO_PROXY`
  reaches either CLI, and neither the networks nor the egress container are
  created per run. The proposal is to pass the proxy variables by name at
  `docker exec`, the way the credential is passed, and to keep `docker
  create` free of variables.
- **Arm C's forge address.** `drive_c` gives the box
  `http://host.docker.internal:<port>`, which an internal network cannot
  reach. It has to become the egress container's `--forward` port.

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
| `pilot_wall_seconds` | 57600 | 12 × 3600 + 15 × 900 = 56700, rounded up to 16 h |
| `pilot_candidate_cost_usd` | 100 | the CLI's own estimate, compared after the fact. **Ruling**: a figure, or `not_enforced` on a subscription |
| `pilot_evaluator_tokens` | `not_enforced` unless L5 shows codex reports usage | an enforced usage limit with unobserved calls stops the pilot (`ledger.refusal`) |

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

## 9. Blockers that stand

1. **The `codex exec --json` event schema** is not verified (L5).
2. **The GPT-6 Sol model id** is unknown, and is left `null` rather than
   guessed. **Ruling**: the id to try at L5. A wrong id is reported, not
   replaced with another model.
