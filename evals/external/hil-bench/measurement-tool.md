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

The v2 tag stays at `ef8b8e1`. This amendment changes no adapter behaviour, prompt, model or evaluation logic. Every file a run's manifest hashes is byte-identical to v2:
- `holder.py`, `drive.py`, `arm-b.md`, `submit.py`, `budget.py`;
- `arm_c_config.json`, `forge_server.py`, `judge_proxy.py`, `harbor_agents.py`.

| file | change | why |
|---|---|---|
| `pins.json` | six `task_images` entries added, nothing else | `harbor_agents.manifest_drift` refuses a model run whose task image is not pinned. v2 pinned only the four development tasks, so it could not run a held-out task |
| `provenance.py` (new) | a read-only check over a finished run's forge records | the post-run detection of #458 (`stage2-protocol.md` § 5). No run imports it |
| `tests/test_stage1.py` | eight checks for `provenance.py` | |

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

Each digest equals the `[environment] docker_image` of that task's `task.toml` at upstream `c5a656e`. The commit that carries this amendment gets its own tag, `hil-bench-mt-v2-s2pins`. Stage 2 records both tags.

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
