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
| `probe_isolation.py` | shows the candidate's sandbox cannot reach the oracle; scans an offline run's candidate and audit inputs for oracle text |
| `build_env.py`, `hostshim/` | builds one task environment with upstream's scripts; the shim is only for Apple Silicon (Docker Desktop's containerd store) |
| `fake_provider.py` | scripted stand-in for the APIs: runs everything above offline, no model |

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
