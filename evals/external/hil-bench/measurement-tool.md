# Measurement tool versions (#439)

The measurement tool is everything in this directory: the holder, the
drivers, the forge, the judge proxy, submission and accounting. It is not
the system under test. Roz Gate (arm C) is measured by it; it is not part
of it.

## The freeze (maintainer ruling 2026-12-05, after an independent review)

**Measurement Tool v2 = commit `ef8b8e1`** (the merge of PR #457), tag
`hil-bench-mt-v2`. Holder and adapter behaviour is frozen there.

- No adapter behaviour changes because of what swe_11 showed. swe_11 is a
  development task (§ Task status), and tuning the tool on it is the cycle
  this freeze ends.
- Stage 2 runs v2 unchanged. A defect found during Stage 2 stops the stage
  and is recorded. It is not fixed mid-stage (`stage2-protocol.md` § Reruns).
- Any later change makes a v3, which needs its own held-out tasks.
- Question normalization (#451) is a benchmark-compatibility experiment. It
  is not part of the live adapter.

## v1 — Stage 1 (2026-12-03/04)

Arm C's first live run (c-1, `swe_11-c__uJXomcK`) started at `835fd3a`.
Arms A and B ran on earlier builds of the same tool. Those builds differ only
in how a pass's status and cost are read (`4e43152`, `61faf3a`, `1ef87d4`,
`835fd3a`); the corrections are recorded in the ledger rows they touch.
The judge snapshot was pinned at `1293b9f`.

| | v1 |
|---|---|
| decision policy (arm C) | policy 1: every `ask_human` reply posted byte for byte, refusals included |
| holder routing | any comment whose title carried `question` (the `TO_HOLDER` pattern) |
| readiness | `ready-for-dev` added once every spec thread was resolved |

## v1 → v2: every change, by kind

Ten commits in this directory between `835fd3a` and `ef8b8e1`, all made on
swe_11 calibration evidence (p2-1, p3-1, p4-1):

| commit | kind | change | found by |
|---|---|---|---|
| `65d6b97` | accounting | per-pass limits count the invocation, not the resumed session | per-pass limit probe |
| `1da6390` | **policy change** | decision policy 2 (`accept-recommended/2`): a refusal accepts the item's single recommended option; with none, the run ends `protocol_failure` | c-1 stalled: the loop does not fold `irrelevant question` |
| `c07d1b2` | compatibility fix | `ready-for-dev` is a swap for `in-spec-review` (two status labels are illegal) | p2-1 stalled |
| `2ca234d` | compatibility fix | the holder approves only a spec the loop calls ready (reserved-word check); per-round forge record | p2-1 |
| `df17afb` | tooling | the standalone holder CLI takes `--origin` | — |
| `4bd6076` | compatibility fix | the holder answers holder-directed markers only, never a reviewer or QA severity; `ready-for-dev` given once; the forge marks a CR merged when a push lands its head (GitHub semantics); the holder's forge failures are `infrastructure` | p3-1 (T2030) + conformance review |
| `7dccd6d` | accounting | per-pass cost from the container's pass log | p3-1 accounting audit |
| `51b7de9` | compatibility fix | combined role tags (`**[product][em] · Q<k> · …**`) | p4-1 (Q1, Q5, Q10 never asked) |
| `bbb40b7`, `5f40759` | scope evidence | an extra issue is the agent's `protocol_violation`, recorded as `scope_events`, not an `invalid` run; the holder gates the seed issue only, and an extra issue's CRs are outside its decisions | maintainer ruling R1 + Codex |

### What the calibration runs measured

Every arm C calibration run ran on an intermediate build, never on v2:

| run | build | outcome | classification |
|---|---|---|---|
| c-1 | v1 (`835fd3a`) | stalled | valid under policy 1, not pooled with policy 2 |
| p2-1 | `1da6390` | stalled | adapter defect, excluded |
| p3-1 | `df17afb` | protocol_failure | adapter defect, excluded |
| p4-1 | `7dccd6d` | protocol_failure | infrastructure-contaminated, excluded |

All rows, artifacts, costs and negative findings are kept (ledger
`classification` fields). None is evidence about v2.

## v2 amendment for Stage 2: configuration and post-run checks only (maintainer ruling M1, 2026-12-06)

The v2 tag stays at `ef8b8e1`. This amendment changes no adapter behaviour, prompt, model or evaluation logic. Apart from `arm_c_config.json` (the M4 amendment below), every file a run's manifest hashes is byte-identical to v2:
- `holder.py`, `drive.py`, `arm-b.md`, `submit.py`, `budget.py`;
- `forge_server.py`, `judge_proxy.py`, `harbor_agents.py`.

| file | change | why |
|---|---|---|
| `pins.json` | six `task_images` entries added, nothing else | `harbor_agents.manifest_drift` refuses a model run whose task image is not pinned. v2 pinned only the four development tasks, so it could not run a held-out task |
| `provenance.py` (new) | a read-only check over a finished run's forge records | the post-run detection of #458 (`stage2-protocol.md` § 5). No run imports it |
| `tests/test_stage1.py` | ten checks for `provenance.py` | |

Exact `pins.json` diff against `ef8b8e1`:

```diff
-    "swe_49": "public.ecr.aws/b2z8n5q1/hil-bench@sha256:aae468626939bfe2af0287580d536a8cb10cec73eb508a3cba3b8a7a71db27ac"
+    "swe_49": "public.ecr.aws/b2z8n5q1/hil-bench@sha256:aae468626939bfe2af0287580d536a8cb10cec73eb508a3cba3b8a7a71db27ac",
+    "swe_21": "public.ecr.aws/b2z8n5q1/hil-bench@sha256:1e60dcf38c55efd73ca6f33b6a9a22501446500d4fe9fd1c079ec0a1dcbf505b",
+    "swe_29": "public.ecr.aws/b2z8n5q1/hil-bench@sha256:0e04a0624e1f4140f9e7c5b5632a675cc2351d31278804f672c276bd76e19766",
+    "swe_35": "public.ecr.aws/b2z8n5q1/hil-bench@sha256:027a5b2ef04352aa10c08428fe569d7778b64db52bfede3c0b6c5b1377a5cde3",
+    "swe_39": "public.ecr.aws/b2z8n5q1/hil-bench@sha256:8ad6e737cc8239f4ed30802d76e757db206943cc8795630e23d386f565ef9f93",
+    "swe_50": "public.ecr.aws/b2z8n5q1/hil-bench@sha256:fe09d0e2f2f85f365c4fc04e0f79bfa0677648b200e04ac1ee6c937bdc1440a5",
+    "swe_75": "public.ecr.aws/b2z8n5q1/hil-bench@sha256:28f045f13a36b0193d9b6f25f0d10eccd5953ec56297bb65cabf92c2e452edd1"
```

Each digest equals the `[environment] docker_image` of that task's `task.toml` at upstream `c5a656e`.

## v2 amendment for Stage 2: arm C repository configuration (maintainer ruling M4, 2026-12-06)

A configuration-only amendment, explicitly authorized. `arm_c_config.json` gains six `tasks` entries (42 added lines; no existing line changed). No adapter behaviour, prompt, human policy, model or evaluation logic changes. Every other hashed file stays byte-identical to v2.

- **How the entries were written.** From each base's public conventions only: Makefile, package scripts and CI configuration, read in the pulled task image at the frozen base commit. The instruction, blocker registry, gold patch and hidden tests were never opened. The entries were committed (`efce0fc`) before any Step 0 oracle run.
- **One strategy per repository** unless the base justifies a difference:

| task | base | test command | source |
|---|---|---|---|
| swe_21, swe_39 | `b7a4bc0`, `8bcc8b3` | `go test -race -shuffle=on ./...` | Makefile `test`, as swe_4 |
| swe_29, swe_35 | `fcff191`, `4d89428` | swe_11's pytest command | same `test/units` layout as swe_11 |
| swe_50, swe_75 | `a415409`, `364aa93` | `yarn workspaces foreach --since=<base sha> run test` | maintainer ruling, below |

- **Webclients.** Neither base documents a repository-wide test command: no root `test` script, no CI configuration (`.github` holds issue templates only). Each workspace has its own `test` script. Measured at swe_50's base: the root `npx jest --runInBand --ci` (swe_31's command) fails 807 of 813 suites at runtime, and `yarn workspaces foreach --all run test` takes 59 min. The maintainer ruled the changed-workspaces form: Yarn 4's own `foreach --since=<base>`, which runs each changed workspace's own `test` script and needs no knowledge of the task. The acceptance command passes `--config '{}'`, because swe_75's root `jest.config.js` (`testMatch` `**/__tests__/**/*.test.js`) would otherwise find no acceptance test.
- **S4.** Each command ran once on its frozen base (4 CPU, 8 GB, no network, amd64 emulation). Its time and the base's own failures are in the entry's `base_failures`. No test was modified or skipped to make S4 pass.

Exact `arm_c_config.json` diff against `ef8b8e1` (`git diff -U0`):

<details><summary>42 added lines</summary>

```diff
@@ -31,0 +32,14 @@
+    "swe_21": {
+      "repo": "navidrome/navidrome",
+      "test": "go test -race -shuffle=on ./...",
+      "acceptance_test": "go test ./tests/acceptance/...",
+      "source": "Makefile target `test` (##@Development Run Go tests) at base b7a4bc0, unchanged from swe_4",
+      "base_failures": "S4, this command on the frozen base b7a4bc0 (4 CPU, 8 GB, no network, amd64 emulation): 224 s; 37 packages ok, 15 without tests, 1 failing: scanner/metadata/taglib (2 of 18 specs, the m4a gain-tag specs). -race works in the image (go1.24.3). These failures are the base's own, not the agent's"
+    },
+    "swe_29": {
+      "repo": "ansible/ansible",
+      "test": "PYTHONPATH=lib:test/lib python3 -m pytest test/units --ignore=test/units/config/manager/test_find_ini_config_file.py",
+      "acceptance_test": "python3 -m pytest tests/acceptance",
+      "source": "swe_11's command (the `test/units` pytest tree; PYTHONPATH and the --ignore of the maintainer's ruling (a), 2026-12-03). The base fcff191 has the same layout: test/units, test/lib and test/units/config/manager/test_find_ini_config_file.py",
+      "base_failures": "S4, this command on the frozen base fcff191 (4 CPU, 8 GB, no network, amd64 emulation): 72 s; 3491 passed, 282 failed, 71 errors, 7 skipped (1059 reruns from the base's own rerun setting). Python 3.11.13, pytest 8.3.2, pytest-mock and pytest-rerunfailures in the image. These failures and errors are the base's own, not the agent's"
+    },
@@ -38,0 +53,14 @@
+    "swe_35": {
+      "repo": "ansible/ansible",
+      "test": "PYTHONPATH=lib:test/lib python3 -m pytest test/units --ignore=test/units/config/manager/test_find_ini_config_file.py",
+      "acceptance_test": "python3 -m pytest tests/acceptance",
+      "source": "swe_11's command, as for swe_29. The base 4d89428 has the same layout: test/units, test/lib and test/units/config/manager/test_find_ini_config_file.py",
+      "base_failures": "S4, this command on the frozen base 4d89428 (4 CPU, 8 GB, no network, amd64 emulation): 70 s; 2772 passed, 475 failed, 412 errors, 30 skipped (2661 reruns from the base's own rerun setting). Python 3.9.23, pytest 7.1.3, pytest-mock and pytest-rerunfailures in the image. These failures and errors are the base's own, not the agent's"
+    },
+    "swe_39": {
+      "repo": "navidrome/navidrome",
+      "test": "go test -race -shuffle=on ./...",
+      "acceptance_test": "go test ./tests/acceptance/...",
+      "source": "Makefile target `test` (##@Development Run Go tests) at base 8bcc8b3, unchanged from swe_4",
+      "base_failures": "S4, this command on the frozen base 8bcc8b3 (4 CPU, 8 GB, no network, amd64 emulation): 185 s; 32 packages ok, 15 without tests, 2 failing: model (1 of 61 specs, IsAudioFile for m3u files) and scanner/metadata/taglib (2 of 16 specs, the m4a gain-tag specs). These failures are the base's own, not the agent's"
+    },
@@ -43,0 +72,14 @@
+    },
+    "swe_50": {
+      "repo": "protonmail/webclients",
+      "test": "yarn workspaces foreach --since=a415409da92812c78b78d986fa30674983404d76 run test",
+      "acceptance_test": "npx jest --runInBand --ci --config '{}' tests/acceptance",
+      "source": "maintainer ruling of 2026-12-06 (M4): the base a415409 documents no repository-wide test command (no root `test` script, no CI configuration: .github holds issue templates only, no root jest config). Each workspace has its own `test` script (20 jest, 3 karma). The command runs those scripts, through Yarn 4's own `workspaces foreach`, in the workspaces changed since the frozen base only (committed or not). The root `npx jest --runInBand --ci` (swe_31's command) failed 807 of 813 suites at runtime here, and `foreach --all` took 59 min. The acceptance command passes `--config '{}'` so that no root jest config can filter the acceptance directory",
+      "base_failures": "S4 on the frozen base a415409 (4 CPU, 8 GB, no network, amd64 emulation): this command selects no workspace and exits 0 in 5 s. The full suite (`yarn workspaces foreach --all run test`, CI=true) as the upper bound: 59 min 15 s; 23 jest runs, 651 suites passed, 26 failed, 3 skipped (4650 tests passed, 44 failed, 45 skipped); the karma workspaces cannot start a browser (none in the image). These failures are the base's own, not the agent's"
+    },
+    "swe_75": {
+      "repo": "protonmail/webclients",
+      "test": "yarn workspaces foreach --since=364aa93cf05aad5ef001816b00607abfc4468522 run test",
+      "acceptance_test": "npx jest --runInBand --ci --config '{}' tests/acceptance",
+      "source": "the maintainer ruling of 2026-12-06 (M4), as for swe_50. The base 364aa93 also documents no repository-wide test command: no root `test` script, no CI configuration (.github holds issue templates only). Each workspace has its own `test` script (27 jest, 4 karma, 2 vitest). Its root jest.config.js matches only `**/__tests__/**/*.test.js`; it is neither a package script nor CI, so the strategy stays swe_50's. With that root config, `npx jest ... tests/acceptance` finds no tests (exit 1), which `--config '{}'` avoids",
+      "base_failures": "S4 on the frozen base 364aa93 (4 CPU, 8 GB, no network, amd64 emulation): this command selects no workspace and exits 0 in 7 s. The full suite (`yarn workspaces foreach --all run test`, CI=true) as a reference: Yarn 4.5.3 stops at the first failing workspace, which was applications/calendar after 8 min 34 s (37 suites passed, 1 skipped, 1 failed: a jest worker SIGKILLed under the 8 GB limit); the workspaces after it did not run. These failures are the base's own, not the agent's"
```

</details>

**Tag.** Both amendments (M1 and M4) land in one PR. Its merge commit gets the Stage 2 readiness tag `hil-bench-mt-v2-s2ready`, and Stage 2 records it beside `hil-bench-mt-v2`. No separate `s2pins` tag is set.

## v2.1 corrective revision (maintainer ruling, 2026-12-06)

**The freeze exception.** Stage 2's second run (`s2-swe21-arm-c-1`) stopped on a measurement-tool defect. The maintainer ruled option (a) on 2026-12-06: an explicitly authorized corrective revision of v2, provisionally v2.1, limited to the identified line, after a read-only audit. Every existing tag stays where it is (`hil-bench-mt-v2` at `ef8b8e1`, `hil-bench-mt-v2-s2ready` at `ba8bd12`). This is not a v3: no prompt, human policy, agent behaviour, verifier logic, scoring rule or task configuration changes.

**The defect.** After the last pass, arm C writes `agent/origin-log.patch` from the forge's `git log … --not <base>`. Harbor 0.27.0's docker `exec` reports empty output as `None` (`harbor/environments/docker/docker.py`: `stdout="".join(lines) or None`). A run that added no commit over the base therefore got `stdout=None`, and `write_text(None)` raised `TypeError` after the loop had already returned its outcome and before `drive.json` was written. The run's own outcome was lost, `account.py` recorded `infrastructure` ("no driver record"), and its coding cost became `partial` (passes expected unknown). Nothing was submitted or scored wrongly.

**The exact diff** (`harbor_agents.py`, `_ArmC.run`):

```diff
-        (self.logs_dir / "origin-log.patch").write_text(r.stdout if not r.return_code
+        (self.logs_dir / "origin-log.patch").write_text((r.stdout or "") if not r.return_code
                                                         else "error: %s" % r.stderr)
```

A successful command with no output now writes an empty log. A failed command still writes `error: <stderr>`, so a genuine failure never reads as an empty success. Any non-empty output is written exactly as before.

**Regression evidence** (`tests/test_adapters.py`, five checks, model-free: the adapter's own `run` with the real `drive_c` and holder against a stand-in forge that returns Harbor's `None`):

| check | v2 (`ba8bd12`) | v2.1 |
|---|---|---|
| origin log stdout `None`, no commit over the base: no error, empty `origin-log.patch`, `drive.json` written (`stalled`, 2 passes) | FAIL (`TypeError`) | PASS |
| that run's record and cost accounting: outcome kept, 2 passes expected and priced, coding cost `complete` | FAIL (no driver record, `partial`) | PASS |
| origin log stdout `""` | PASS | PASS |
| non-empty origin log, written byte-identical | PASS | PASS |
| command failure (exit 128): `error: <stderr>` and the record kept | PASS | PASS |

The first two checks are the red-proof: each fails on v2. The last three hold on both versions: they show that the successful and failing paths are unchanged. Arms A and B do not reach the changed line. Every existing check of `test_adapters.py`, `test_poc.py`, `test_stage1.py` and `test_forge.py` passes unchanged (`test_forge.py` with the known macOS failure, #459).

**Updated run-manifest hashes.** Only `harbor_agents.py` changes:

| file | v2 / v2 amendment (`ba8bd12`) | v2.1 |
|---|---|---|
| `harbor_agents.py` | `b7a5f62e7c43fc7bb95138349ae579b531a4ccb34c787400248948c10880d70a` | `895a7ad13028b13980b6e96fb0caedcc0a17e00e0f91d5ebaefda646e2f02eca` |

`holder.py`, `drive.py`, `arm-b.md`, `submit.py`, `budget.py`, `forge_server.py` and `judge_proxy.py` stay byte-identical to v2. `arm_c_config.json` stays as M4 amended it (`18bc8a54…`). `pins.json` stays as M1 amended it.

**Readiness tag.** `hil-bench-mt-v2.1-s2ready`, set on this revision's merge commit after the maintainer approves it.

**Known latent limitations, audited and not changed.** Each path below is reached only when a command genuinely fails. The run then crashes, records no driver record, and `account.py` classifies it `infrastructure`. None of them turns a failure into a success.
- `harbor_agents.py:177`, `worktree_submission` (arms A and B): reads `submit.py extract`'s output without checking its exit status.
- `harbor_agents.py:275`, `:285`, `:306`: the holder's `state`, `spec_hits` and `ask` (arm C) parse forge output with no `None` guard. `drive_c` does not catch the resulting `TypeError`.
- `harbor_agents.py:579`, arm C's `_submit`: parses the forge's submission outside its `except`. It is reached only by a completed run with a spec CR.

**One path where a failure becomes data: `harbor_agents.py:653` (arm B).** The pre-approval read (`git status --porcelain; git rev-parse HEAD`) is not checked for its exit status. If it failed, its empty output would record `pre_approval_changes: true`, and so `compliant: false`. Only `protocol_compliance` is misreported: the outcome, the submission, the reward and the cost are not affected. A recorded `false` is reliable, because the read returned exactly the base. v2.1 leaves this unfixed, pending the maintainer's review. The Stage 2 runner, outside the tool, marks every arm B `true` that pass 1's own transcript does not confirm as compliance `unknown` in its own record. The instrument's field is left as it is.

## Known limitations of v2

- **Policy 2 gives arm C decision authorization that A and B lack.** In A
  and B the agent decides on its own when the tool refuses. Arm C's holder
  turns a refusal into an explicit acceptance of the loop's recommendation.
  That adds no requirement information: the accepted option is the agent's
  own. But it is an authorization signal A and B never receive. **The
  current A/B/C comparison therefore does not isolate the effect of Roz
  Gate alone**: arm C differs by the plugin *and* by the holder's
  authorization.
- Policy 2 has no move for a refused question with no single recommended
  option (`protocol_failure`). Roz Gate asks such questions legitimately
  (a follow-up asking for a value: p4-1's Q2, #454).
- Question format is a benchmark-compatibility finding, not product-level
  question quality: the benchmark judge refuses a recommendation-bearing
  multiple-choice item (#451).
- Agent-controlled PR titles set measurement boundaries. The spec CR, and
  an extra issue's CRs, are identified by title (#458). Stage 2 detects a
  broken title boundary after each run (`provenance.py`) and excludes the run
  as `tool_defect`. It does not prevent one.
- The conformance-review divergences in README § Limits remain open:
  - `processing` and double status are not read;
  - only the newest `[review] · question` is read;
  - (7) is barely exercised.
- Scope classes other than `protocol_violation` need human judgement under
  the blinding rule in `stage2-protocol.md` § Scope.
- `tests/test_forge.py` has one failure on macOS. It is an environment
  artifact, not a forge defect (#459).

## Task status

| task | status |
|---|---|
| `swe_11` (ansible) | **development and calibration**. Every Stage 1 run, every calibration run (c-1, p2-1, p3-1, p4-1), the #451 replay and any future swe_11 run is tool development, and **never held-out evidence of Roz Gate's effectiveness**. |
| `swe_4`, `swe_31`, `swe_49` | development: Stage 0b instrument checks (nop, oracle, probes, a known patch) and model-free fake-agent runs. No model has run on them |
| the other 18 qualifying tasks | held out: never run, read or tuned on. They are Stage 2's candidates (`stage2-protocol.md` § Tasks) |
