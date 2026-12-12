# SWE-Clar specification-stage adapter (#464)

Measures Roz Gate's **clarification policy** with SWE-Clar stages 1 + 3
(clarification with a simulated client, then the audit of requirement
understanding). Not the plugin, its hooks, forge or multi-agent loop, and
not SWE-Clar's implementation stage. Nothing here touches Roz Gate core or
`evals/external/hil-bench/`. Upstream is used unmodified at the pin in
`freeze.json`.

| file | what it is |
|---|---|
| `appendix.txt` | arm R's only difference from arm U, appended to upstream's `CLARIFICATION_SYSTEM`; frozen (`freeze.json`), sourced line by line in `appendix-provenance.md` |
| `freeze.json` | appendix sha256 and commit, upstream pin, development task, held-out tasks (chosen from task IDs only) |
| `driver.py` | one trial: stages 1 + 3, stop at `coding.agent`; arm `U` or `R`; refuses a held-out task without `--allow-held-out` and limits without `approved_by` |
| `meter.py` | per-trial proxy every role calls through: cost cap and wall time enforced outside the agent; ledger per call and role |
| `grade.py` | exports upstream grader requests from the saved audit answers, grades them through the meter, aggregates the clarification score |
| `vendor/` | upstream's grader (`audit/grade_saved_answer.py` at the pin) with `reasoning_effort` 'max' changed to 'xhigh', its rubric and licence unchanged; `vendor.json` records the upstream revision, source and vendored sha256; `grade.py vendor-check` verifies them |
| `limits.smoke.json` | the approved per-trial limits (setting A), identical for both arms |
| `prices.json` | USD per MTok per model, with sources |
| `models.*.example.json` | role settings A (paper roles: GPT-5.6 Luna) and B (Claude Sonnet 5.5); candidate Claude Haiku 5.5 in both |
| `probe_isolation.py` | shows the candidate's sandbox cannot reach the oracle; scans an offline run's candidate and audit inputs for oracle text (lines also in the candidate's task workspace are not oracle text: amendment F) |
| `build_env.py`, `hostshim/` | builds one task environment with upstream's scripts; the shim is only for Apple Silicon (Docker Desktop's containerd store) |
| `fake_provider.py` | scripted stand-in for the APIs: runs everything above offline, no model |
| `preflight.py` | the Phase 2 live endpoint preflight: one minimal call per role through the meter (`--fake` for offline) |
| `scan_session.py` | turns a live trial's session JSON into `probe_isolation.py` payload-scan rows (approved client replies cut out) |
| `phase3.py` | Phase 3: the seeded schedule, the run over it (single-runner lock, aggregate cap, stopping rules, trial classes, integrity checks before and after grading) and the report; `freeze --catalog` writes the hashes into the manifest, `check` verifies them and the local images |
| `phase3-manifest.json` | Phase 3 frozen execution manifest: design, seed and schedule hash, budget and its enforcement, image digests, frozen file hashes, scoring, missing data, failure classes, stopping rules, G1–G5, reporting plan, deviations from the paper |
| `limits.phase3.json` | Phase 3 limits, **proposed**: `approved_by` is empty until approval, and is the only field that may change after the freeze |
| `tests/` | `test_accounting.py` (every meter accounting amendment), `test_phase3.py` (schedule, aggregate cap, stopping rules, classes, report), `redproof.py` (each test fails on the revision before its amendment, or on a seeded mutant) |

## Use

```sh
U=<SWE-Clar checkout at the pin>; B=<build dir>; H=evals/external/swe-clar
python3 -m venv .venv && .venv/bin/pip install -r $U/harness/requirements-dev.txt
npm ci --prefix $U/harness/pi
.venv/bin/python $H/build_env.py --upstream $U --out $B --task SWECLAR-013

# offline (fake provider, no model): start fake_provider.py, then add
#   --upstream anthropic=http://127.0.0.1:<port> --upstream openai=http://127.0.0.1:<port>
# to the commands below, with a limits file whose approved_by is set.

ANTHROPIC_API_KEY=... OPENAI_API_KEY=... .venv/bin/python $H/driver.py --arm R \
  --task SWECLAR-013 --models $H/models.paper-roles.example.json \
  --limits <approved limits> --upstream-repo $U --catalog $B/catalog.json --out <new dir>
OPENAI_API_KEY=... .venv/bin/python $H/grade.py run --trial <that dir> --upstream-repo $U \
  --limits <approved limits> --model gpt-5.6-luna --key-env OPENAI_API_KEY \
  --base-url https://api.openai.com/v1
.venv/bin/python $H/probe_isolation.py --upstream-repo $U --catalog $B/catalog.json \
  --task SWECLAR-013 --out probe.json
```

Phase 3 (once approved; one trial at a time, keys loaded only inside the
driver and grader subprocesses). One runner per root: `run` holds an exclusive
lock on `<root>/phase3.lock`. Per trial it runs the driver, then the
execution-side integrity checks (isolation scan and probe, which must finish
cleanly to count as verified, and the key scan), and starts paid grading only if
all of them passed and no execution call had unknown usage; a final key scan
follows grading. Before each trial it stops on unknown usage in any ledger under
the root, the preflight's included. `check` and `run` verify each task's whole
catalog entry (`catalog_entry_sha256`, written by `freeze --catalog`) and that
the local image ID is the approved digest. Isolation also requires full
model-trace coverage, checked by `scan_session.py` against the session's step
records, and established client-reply provenance: only a client record already
answered when the call was made is cut, never a substring, and a reply that
cannot be attributed makes isolation unverified; the key scan must run with both keys loaded and exit 0, or it is an
unsuccessful scan (harness_error), never a 0-match pass; and a ledger row is
complete only if `complete` is exactly `true`. `regrade --trial <id>` (same arguments
as `run`) is the declared deviation of 2026-12-12, for the trial the manifest's
`regrade.authorized_trials` lists only: it regenerates the trial's scan rows from its
session (coverage and provenance checked, equal to the saved rows), re-checks them
with the corrected scan (model-free) and grades through the runner only if clean.
A trial the manifest's `accepted_stops` lists with exactly its class (Paul's ruling
of 2026-12-12 on trial 13, a declared deviation from S3) no longer stops the run but
still counts as not complete for G1 and S4, and `report` marks it; any other stop
still stops the run. A later `run` resumes the schedule:

```sh
.venv/bin/python $H/phase3.py check --manifest $H/phase3-manifest.json --catalog $B/catalog.json
.venv/bin/python $H/phase3.py run --manifest $H/phase3-manifest.json --root <new dir> \
  --upstream-repo $U --catalog $B/catalog.json --env-file <keys file>
.venv/bin/python $H/phase3.py report --manifest $H/phase3-manifest.json --root <that dir>
```

Each trial directory holds the session JSON, `ledger.jsonl`, `manifest.json`
(arm, hashes, limits, stop reason, cost: candidate operational vs
measurement, per role) and, after grading, `grading/score.json`.

## Notes

- Claude profiles set `reasoning: false`. Pi 0.73.1 would otherwise send
  `thinking: {type: "enabled"}`, which every Claude 5.5 model rejects with
  400; with no `thinking` field the model's default adaptive thinking runs.
- **API compatibility amendment (ruled 2026-12-07).** gpt-5.6-luna rejects
  `reasoning_effort: "max"` (it accepts none, low, medium, high, xhigh). In
  setting A the client, supervisor, inline judge (`thinking: "xhigh"` with
  `thinking_level_map {"xhigh": "xhigh"}`, so Pi sends `xhigh`) and the final
  grader (vendored, above) run at `xhigh`. This deviates from the paper's
  `max` setting; `xhigh` is not claimed to behave like `max`. The meter
  forwards every request unchanged.
- **Responses API amendment (ruled 2026-12-07).** gpt-5.6-luna refuses
  function tools with `reasoning_effort` on Chat Completions, so the client
  and supervisor (both offer `read`) use Pi's `openai-responses` API
  (`/v1/responses`, `reasoning.effort: "xhigh"`); the inline judge and the
  grader stay on Chat Completions. This deviates from the paper's execution
  configuration and is not claimed equivalent to Chat Completions. What Pi
  sends differs by endpoint: `store: false`, no `previous_response_id` (the
  whole conversation is in each request), `include:
  ["reasoning.encrypted_content"]` (encrypted reasoning is replayed across a
  turn's tool round trips, which Chat Completions does not do),
  `reasoning.summary: "auto"`, a per-session `prompt_cache_key` and
  `session_id` header, non-strict function tools, `max_output_tokens`. The
  meter prices Responses usage from the terminal event (`input_tokens`
  includes cached tokens, `output_tokens` includes reasoning tokens) and
  refuses a request naming server-side state.
- The grader calls Chat Completions without `max_tokens`, so the meter
  reserves the model's full output limit per call (Sonnet 5.5: about $1.28);
  a grading cap must exceed one such reservation.
- A budget stop, wall-time stop or provider refusal fails the trial, as
  upstream counts it.
- **Restricted preflight artifacts (ruled 2026-12-07).** Upstream's runtime
  writes each sandbox's preflight result, output included, as `preflight.json`
  in the trial's state. They are restricted: `phase3.py run` makes them
  owner-only and records path, size and sha256 in `restricted.json`; the
  credential scan and the report never open them; they are never bundled or
  committed.
- **Cache writes (Phase 3 preparation, 2026-12-07).** OpenAI reports prompt-cache
  writes as `cache_write_tokens`, part of `input_tokens`, billed per TTL at
  1.25x (30 min) or 2.5x (12 h) the input price (pricing page and
  prompt-caching guide). The meter prices Responses writes per TTL and fails
  closed (charges the reservation, stops the trial) on any cache-write usage
  it cannot price: a write count without a matching TTL split, a TTL with no
  price, a count that is not a non-negative integer, and Anthropic 1-hour
  writes. **Chat Completions (ruled 2026-12-07):** for gpt-5.6-luna only,
  `cache_write_tokens` are taken to sit inside `prompt_tokens` (an accounting
  assumption from the observed usage, not a documented contract) and are priced
  at the 30-minute write price, the only TTL Chat Completions offers; ordinary
  input is `prompt_tokens - cached_tokens - cache_write_tokens`; writes for
  another model, or cached + written above `prompt_tokens`, fail closed. The
  reservation uses the dearest of the input and cache-write prices.
