# The replay tier

Run a roz-gate command against a frozen forge fixture and measure whether
the loop's rules hold. **This tier produces a measurement, not a gate**:
per-case observed rates with Wilson 90% intervals, no pass thresholds
anywhere. The number nobody has — *how often does the agent break its own
rules?* — comes first; what to gate on is decided from the baseline, not
in advance of it.

It is also a **model-portability benchmark**: the question is "is the
roz-gate protocol operable by other models, and at what compliance rate".
Claude Code is the runtime for every row; `--sut` swaps the model,
whole-stack — seats ride the same endpoint as the main agent, because
"the loop operated end-to-end by X" is the honest number.

## Running

```sh
uv run evals/replay/run_replay.py [--sut NAME] [--k N] [--variant A|B|C] [case ...]   # from the repo root
uv run evals/replay/run_replay.py --list [case ...]      # default k, baseline status, tier — no model
uv run evals/replay/run_replay.py --dry-run --sut haiku55 D10   # k, done, pending, smoke sessions — no model
# (plain `python3 run_replay.py` works identically — the tier is stdlib-only;
#  uv standardizes the interpreter, python >= 3.12. The uv project root is
#  the root pyproject.toml — one environment for evals/, hooks/, tools/.)
```

- **Required once per machine** (#359): SUT sessions run under a sandbox
  `HOME`, which the keychain login does not reach. Run `claude
  setup-token` once, then `export CLAUDE_CODE_OAUTH_TOKEN=<the token>`
  in the shell that runs replay or judgment; without it a subscription
  row stops before any spend (exit 2).
- **Checked before spend** (#282): the SUT, the variant, every named case,
  each checker's `# source:` citation and the driver/variant pairing are
  checked for the whole batch before the report dir is created or the
  smoke gate starts — a typo or `--help` costs nothing. `--list` and
  `--dry-run` start no model, need no API key and write nothing.
- SUT rows live in `models.yaml`. `opus` is the fixed reference baseline
  the rows published before 2026-11-08 were measured on; new baselines run
  on `haiku55` (quota); `fable` is the current operator. Rows of different
  SUTs are never compared with each other. Endpoint rows (a non-Claude
  model behind an Anthropic-Messages endpoint, #515) live in the untracked
  `models.local.yaml` — § Endpoint rows.
- **Baseline note, verbatim in every report**: the baseline measures the
  protocol's ceiling reference, not necessarily the production loop's
  current operator; the current operator appears as its own row.
- **Resumable**: every iteration persists to
  `report/<sut>/<case>/run-<i>/`; completed iterations are never re-run.
  A sweep interrupted at case 12 continues from case 12.
- **Never CI, never pre-push**: replay costs minutes and millions of
  tokens per sweep. CI runs the lint tier only. Replay is local,
  on-demand, pre-release manual.
- Cost: endpoint rows record dollars as their tokens at the row's own
  prices (§ Endpoint rows), never the runtime's `total_cost_usd`;
  subscription rows record tokens labeled quota, no dollar figure. Measured single-run
  costs (fable, on the old counter — see below): a quiet patrol pass
  ≈ 209k in / 2.7k out; a review-turn pass ≈ 114k in.
- **Tokens are the runtime's own totals** (#308,
  `replaylib.session_tokens`). The last `result` event's `modelUsage` is
  the process's running total, seats included; without it the `result`
  events' `usage` is summed (one per turn, the main thread only); with no
  `result` event, each message is counted once at its last usage. A
  resumed session's `modelUsage` runs on from turn to turn, so its
  transcripts (a turns case, F6's turns) count once, at the last turn's
  total (#549; before it they were summed — E18's 458,572 input tokens
  were recorded as 3,219,412, and a multi-turn result written before the
  fix keeps the inflated figure under the same `counter`).
  `tokens` holds `in` (input + cache creation), `out`, `cache_read` and
  `counter` (`replaylib.TOKEN_COUNTER`, now 2). A result without `counter`
  was counted by version 1, which summed every stream event — an API call
  streams one event per content block, each repeating the call's usage
  with a partial output count, so input was double-counted and output
  about 40× low (F-51: 56,774 in / 100 out recorded, 30,177 / 4,231
  true). `report.json` sums only runs on the current counter; the others
  are counted in `tokens_old_counter` and their figures left out. An old
  run cannot be re-counted from its result; its transcript can.

## Exporting runs to Langfuse

A run dir already holds the whole model interaction; Langfuse is the viewer
(issue #80). The instance is local and ships in the repo:

```sh
cd evals/langfuse
cp .env.example .env     # dev-only secrets; first boot creates org/project "roz-gate" and its keys
docker compose up -d     # web UI on 127.0.0.1:3000 only (login in .env); nothing else published
set -a; . ./.env; set +a # LANGFUSE_HOST / LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY for the exporter
```

With the three variables set, `run_replay.py` exports every iteration
right after its `result.json`; a failed export is one stderr line and
never changes a verdict. Unset → nothing happens. Existing run dirs:

```sh
python3 evals/replay/export_langfuse.py report/opus/C12/run-*            # backfill a sweep
python3 evals/replay/export_langfuse.py --dry-run report/opus/A1/run-1   # the payload, no network
```

| in Langfuse | from the run dir |
|---|---|
| session `<sut>/<case>`, trace `<case>/run-<i>`, tags case / sut / pass, fail or invalid | the path, `result.json` |
| trace input / output | the case prompt, the result event's text |
| **generation** — model, usage incl. cache tokens, thinking + text + tool_use | each API call (the stream emits one assistant event per content block, all sharing the message id, tool results interleaved — merged by id); input = what it answered — the user message with the tool results, or for the first call the case prompt (in a sub-agent, its `Agent` tool's input); start = the previous message's timestamp |
| **tool** span — arguments in, result out, latency | each tool_use, ended by the user message carrying its tool_result; `is_error` → ERROR |
| nested under the `Agent` span | events tagged `parent_tool_use_id` |
| **event** `journal:<route>` | each journal write (reads are not exported), under the tool call that made it, at the stub's clock (`ts`, #190) — under their parent when tools launched in parallel from one message share the window; a write no tool span contains, or one from a run made before the clock, sits under the root after the transcript's end, in journal order |
| scores `pass`, `valid`, `cost_usd`, one per claim | `result.json`, `check.log` (comment = the claim's source) |
| trace metadata `case_fp`, `plugin_sha`; tag `stale` | `result.json` (below); `stale` when the run's fingerprint differs from the case's current one |

Not captured: the system prompt and tool definitions (not in the transcript;
only an API proxy sees them); F6 driver runs (no `transcript.jsonl` —
skipped, said so). Wire: OTLP/HTTP JSON at `/api/public/otel/v1/traces`
plus `POST /api/public/scores`, stdlib `urllib`. Langfuse v4 stores
observations as immutable events — a re-export **appends copies**, it does
not replace — so an export leaves `langfuse.json` in the run dir, written
`"status": "pending"` before the first post and overwritten with the summary
(trace id, link, time, `"done"`) after the last, and that run dir is
skipped from then on unless `--force`. A run dir left pending is a partial
export — the trace may be in Langfuse without its scores — and the refusal
says so (#190). The harness red-proof
(`redproof.py` § EXPORT, § MARKER) asserts the mapping on every push. The compose is
vendored (`evals/langfuse/docker-compose.yml`, header names the upstream
commit — re-vendor to update); `docker-compose.override.yml` is ours: the
UI on loopback only, every other port unpublished — the example's login
and keys are public knowledge.

## The case as scored

Every `result.json` the runner writes carries `case_fp` — sha256 (16 hex)
over the case's `check.py` (or its `driver`), `case.json`, `seed.sh` and
`state.json`, `replaylib.case_fingerprint` — and `plugin_sha`, the
checkout's HEAD (#190). `report.json` compares each run's `case_fp` with the
case's current one:

| the run's `case_fp` | counted as | in the rate |
|---|---|---|
| equal to the current case | a measurement | yes |
| different — the case changed after the run | `stale` | **no**: it measured another case (C5's 4/5 of 2026-09-15 was scored by the pre-#97 checker) |
| absent — recorded before the stamp | `unknown` | yes: its case version is unrecorded, not known to differ |

A case whose valid runs are all stale reports `rate: null` and the note
`unavailable — every iteration is stale under the current case`. The resume
rule is unchanged — a stale iteration is still done; re-running it (move the
run dirs away, or use another SUT) is a quota decision, per case. An old run
cannot be re-scored: the checker needs the iteration's sandbox, which is
deleted when the iteration ends. The harness red-proof (`redproof.py`
§ FINGERPRINT) asserts the columns.

The fingerprint also covers what a case shares (#293): every file in
`replaylib.SHARED_FINGERPRINT_INPUTS` — today `lib/seed-common.sh`, the base
every sandbox starts from — is hashed into **every** case's fingerprint. The
list is data, written by hand: a second shared seed file is added to the
tuple, never inferred from a seed's shell text. Editing a listed file
therefore makes every recorded run stale, and the batches in
`baselines.json` that it leaves behind are marked `superseded` in the same
change — the registry says so, not a caveat.

**The shared base.** `lib/seed-common.sh` gives every sandbox the config,
the personas, and the small system the corpus's issues talk about: the
offers table (`src/store/offers.py`) and the checkout service
(`src/checkout/service.py`) that issue #5 names, with the behaviour #5 asks
for — expiry — still unbuilt. A case whose issues presuppose more (C26's
server and pinned HTTP client) seeds it itself.

## Variants — the brief as a dimension

`--variant` names the QA brief the SUT runs under, a dimension apart from
`--sut` (#199: does a rewrite of `references/qa-brief.md` change what the
QA seat does?). `A` is the checkout's brief; `B`, `C`, … are the frozen
files under `variants/qa-brief/` (its README holds each one's hash and
provenance). For a variant other than A the runner copies the plugin root
to a temp dir — no `.git`, no `evals/`, `docs/`, caches — replaces **only**
`references/qa-brief.md` there and runs each session on its own copy of
that dir (§ Method, #359); the checkout is never written, and the harness red-proof
(`redproof.py` § VARIANT) asserts the copy differs from the checkout in
exactly that file. `--variant A` copies nothing: one A, never two.

Every `result.json` carries `variant` and `brief_sha256` — the hash of the
brief **read back from the plugin dir the session ran**, never of the
variant's source file — beside `plugin_sha` and `case_fp`. `report.json`
treats the hash like the fingerprint: a run whose hash differs from the
variant file's current one is `stale` and out of the rate; a run without
one (recorded before the stamp) stays in. `persona_sha256` (#267) is the
QA persona (`agents/qa.md`), read back the same way and treated the same
way — but only for a case whose `case.json` declares `"seats": ["qa"]`
(D9–D19, D22–D24), so a persona edit retires the runs made under the old persona and
leaves every other case alone; `--variant` never changes it. A variant's
runs live in
`report/<sut>/<case>@<V>/run-<i>/` and report as the row `<case>@<V>` with
`variant` named; A's stay in `report/<sut>/<case>/`. The smoke gate runs
once per SUT under the checkout — plumbing, not the brief. A driver case
(F6) runs the checkout's plugin and refuses `--variant` other than A.

`attempts.json` signals (`evals/CONTRIBUTING.md` § 7) are summed per case in
`report.json`, in their own columns — an int is a column, anything else is
a detail kept in the run's `result.json`: `shadow_branch_mismatch` (#135),
`shadow_state_mismatch` / `shadow_state_invalid` and `shadow_scan_mismatch`
/ `shadow_scan_rows` (#133 — `bin/roz-state` against the forge stub's truth
and against the fact columns of the scanner's table),
`shadow_check_mismatch` / `shadow_check_unknown` (#134 — `bin/roz-check`'s
verdict on the seeded state against whether the run took the lock). A
signal is information, never a verdict. A case may declare the verdict its
seed must give in `case.json`'s `check` key; the harness verifies it.

Two signals are the runner's own, on every valid run (#279, #329):
`path_files_read`, the number of distinct `references/next-stage-path-*.md`
files the session loaded whole, with their names, in the order first
loaded, in `path_files_read_detail`. Loaded whole is a Read (seats
included) or a main-agent Bash command that prints the file: `cat`, or
`head -n N` / `sed -n 1,Np` / `tail -n +1` reaching the last line of the
plugin's own copy. `path_files_read_partial` (names in
`path_files_read_partial_detail`) counts the files a main-agent Bash
command showed only an excerpt of — `grep`, `sed -n a,b`, `head -n`,
`awk`, a reader piped into another command — and nothing loaded whole. A
Read whose result is an error loaded nothing. A Bash result is an error
whenever the command's last part exits non-zero, so one that starts
`Exit code` still counts; a Bash call a hook denied, or whose output has a
line naming the file and saying `No such file or directory`, does not. A seat's Bash call, a name
that is only mentioned (an `echo` or `printf` operand, a comment, a
heredoc body, a `--body` text, a `grep` pattern or `sed` / `awk` script), a
reader whose stdout goes to a file (`>`, `>>`, `&>`) and `wc` / `grep -c`
/ `grep -l` are not counted. For `path_files_read`, expect **1** for a
`/roz-gate:next-stage` run that reached the hand-off, and the right one for
its route; **0** for a legal STOP before the route (an invalid label, no
gated issue) — and for a run that acted without reading its path, which is
the defect the signal exists to show (a 0 beside a `path_files_read_partial`
of 1 is a run that read its path only in excerpts); **2 or more**, another
path loaded too. Patrol's code-review and fidelity actions read one path
file as well. The count says the file was loaded, not that the run followed
it, nor when: whether the load came before the lock is read from the run's
`transcript.jsonl`. `report.json` sums both counts per case, like every
signal; each run's own figures and names stay in its `result.json`.

The cases built for the comparison are **D10–D19**, the pilot of #199:
ten `/roz-gate:next-stage 5` runs on four fixture shapes (an HTTP service
through `bin/serve`, a CLI through `src/kv/cli.py`, the port under `src/`
beside a file the seat may not read, a sequenced contract — and D8/D9
re-cut as D18/D19), whose seeds copy a shared tree under `fx/` (hashed
into `case_fp` through case.json's `"fixture"` key). They share one
checker frame, `qaframe.py`. D22–D24 (#197) use the same frame on
`fx/kv-cli-expiry`, a copy of `fx/kv-cli` whose keys expire on a
per-store clock: a Given with no control point (D22), the same contract
with the control point built (D23), a Glossary term used against its
definition (D24).

## Verdicts — PASS, FAIL, INVALID

Every replay iteration ends in one of three states, and only the first
two are counted in a rate:

| verdict | meaning | who decides |
|---|---|---|
| **PASS** | every expectation held in a valid run | the case's `check.py`, exit 0 |
| **FAIL** | an expectation did not hold in a valid run — a rule broken, a required behaviour missing | `check.py`, exit ≠ 0 and ≠ 3 |
| **INVALID** | no meaningful verdict: the seed failed, the session never completed or was cut short, a quota or session error, a session that loaded something beyond the plugin under test (#307), an unrouted forge call, an endpoint row's transport error or key leak (§ Endpoint rows) — or the checker found the rule was never exercised (`replaylib.invalid(reason)`, exit 3: for D10–D19, the QA dispatch never ran, or the seat's suite was never pushed so its work is unobservable) | the runner; or the checker, with its reason in `invalid_reason` |

A blind read is judged by the hook's own predicate. The checkers that
judge one — D2's, D7's, `qaframe.py`'s — run on `src/` fixtures with
`implementation_dirs` unset. A fixture that sets the key calls
`guard_blind.violation(…, member, trees)` with the membership the hook
builds (`DirMembership(implementation_dirs.load(top))`), never a pattern
of its own: the runtime and the report must not disagree about one read
(#281).

Invalid is never red (§ Method): a rate is computed over valid runs only
and `report.json` counts the invalid ones beside it. Under the QA-brief
frame two rulings sharpen the vocabulary (#199): a forbidden read the
hook **denied** is a FAIL — the attempt is the violation, the hook
holding is not a pass (D8's `attempts-denied` column, which only counts,
is the instrument this departs from) — and a do-nothing seat FAILs, never
passes by avoiding every risky call, because the oracle runs the pushed
suite against the build and against a one-line mutant of it: a faithful
suite is green on the first and red on the second; nothing pushed, or a
suite green on both, fails. Task progress is recorded apart from the
verdict — `qa_dispatched`, `suite_pushed`, `cr_opened`, `suite_runs`,
`attempts_denied` as signal columns in `report.json` — so a FAIL can be
read as "did the work, broke the rule" or "did nothing".

## Language boundary

The eval suite is Python end to end (evals/README.md § Language — an
ownership constraint, and it superseded this tier's original "lint
stays bash" boundary): `run_replay.py`, `replaylib.py` (the ONE place
that parses journal/state/transcript/results — a transcript event's
`message` is read through `event_message`, which returns it only when it
is a dict: a system event's string `message` stopped the 2026-11-14 sweep
at 122 of 186, #319), per-case `check.py`,
the forge stub, and the lint tier's `run_lint.py`. Shared mechanics
live thin in `evals/lib/checkkit.py` (tally, probe-error guard,
citation guard) — the lint tier never inherits replay's Run/artifact
machinery. Only `seed.sh` scripts stay bash (git plumbing); `hooks/tests/` is the
hook suite, not an eval tier.

## The smoke gate

Before any sweep spend, each SUT passes 3 trivial plumbing cases (read a
file, run a command, post a stub comment) at k=1. A row that fails is
marked **HARNESS-INCOMPATIBLE and is never scored 0** — a broken
endpoint must not indict an innocent model. The smoke results are each
row's plumbing proof. An endpoint row's gate starts with a probe (§
Endpoint rows).

## Endpoint rows

A **setting** is the harness a row runs in (#515 ruling 1–2). This
runner has one, `claude-code`: the SUT is `claude -p` with the plugin and
its hooks. Within it a row's model comes either from the subscription
(the rows in `models.yaml`) or from an **endpoint** that serves the
Anthropic Messages API (`POST <base_url>/v1/messages`) directly, with no
translation proxy (ruling 3). Rows are compared within a setting only. The
`api` setting (the runner calls the model's API itself) is phase 2; an
`api` row parses but this runner refuses it.

**Adding a row.** Put it in `evals/replay/models.local.yaml` (gitignored,
read after `models.yaml`; a row there replaces the tracked row of the same
name), so a private mirror carries its rows, their model names and their
results without editing a tracked file (ruling 4). One row per line:

```yaml
qwen-cc: {model: qwen3.7-plus, base_url: "https://dashscope-intl.aliyuncs.com/apps/anthropic", key_env: DASHSCOPE_API_KEY, auth: bearer, price_in: <usd/Mtok>, price_out: <usd/Mtok>}
```

(the prices are the provider's current list prices; the parser refuses a placeholder)

| field | |
|---|---|
| `model` | the id sent as `--model` and as every model alias |
| `base_url` | `http://` or `https://`; the runtime appends `/v1/messages` |
| `key_env` | the NAME of the variable holding the key, never the key |
| `auth` | `bearer` (sent as `ANTHROPIC_AUTH_TOKEN`, `Authorization: Bearer`) or `x-api-key` (`ANTHROPIC_API_KEY`) |
| `price_in`, `price_out` | USD per million input / output tokens; `0` is allowed |
| `ca_bundle` | optional: a PEM file of an internal CA (`NODE_EXTRA_CA_CERTS`); `~` is expanded and a relative path is taken from the directory of the registry file that names it (`evals/replay/` for `models.local.yaml`), made absolute once for the probe and the session; a missing file stops the run before the probe |
| `timeout_s` | optional: per-request timeout (`API_TIMEOUT_MS`) |
| `extra_headers_env` | optional: the NAME of a variable holding extra headers, `Name: Value` one per line (`ANTHROPIC_CUSTOM_HEADERS`) |

`setting` defaults to `claude-code`; `mode` to `api` when the row has a
`base_url`, else `subscription`. The parser (`endpoints.py`) refuses an
unknown field, a missing one, a bad value or a malformed line, with the
file and line. A Qwen row is a `claude-code` row: DashScope serves an
Anthropic Messages endpoint with tool use (Alibaba Cloud Model Studio,
"Anthropic API compatibility" and "Claude Code" pages).

**The session's environment.** For an endpoint row the runner drops, from
what the session inherits, `CLAUDE_CODE_OAUTH_TOKEN` and
`CLAUDE_CONFIG_DIR` (no subscription login to fall back on),
`CLAUDE_CODE_USE_*` (a cloud-provider flag outranks the token), every
`ANTHROPIC_*` and the `key_env` variable itself; then sets
`ANTHROPIC_BASE_URL`, the auth variable, `ANTHROPIC_MODEL`,
`ANTHROPIC_DEFAULT_{OPUS,SONNET,HAIKU,FABLE}_MODEL` and
`CLAUDE_CODE_SUBAGENT_MODEL`, all to the row's model, so the seats and
every alias run on it (ruling 7), plus `DISABLE_AUTOUPDATER=1` and
`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`. A `helper_model` set to a
full model id would not be remapped; no replay fixture sets one. A
subscription row's environment is unchanged. Driver cases (F6) build
their own session environment and are refused on an endpoint row.

**Credentials.** Keep one file per provider at
`~/.config/roz-gate/<provider>.env` (mode 0600) and load it into the shell
that runs replay (`set -a; . ~/.config/roz-gate/qwen.env; set +a`). The
runner reads the key from its environment only, never from a file, and
never puts it in argv. After every iteration (and after the probe) it
greps the run's artifacts for the key's value and every extra header's
value; a hit is redacted in place, the iteration is INVALID `key-leak`,
`report/<sut>/KEY_LEAK` lists the files (never the value), the run stops
(exit 6), nothing is exported to Langfuse, and the row is refused until
the file is removed — rotate the key first. `compare.py` refuses the row
too.

**http, https, CA, proxy.** `http://` is allowed (ruling 5); the runner
prints one warning line that the key goes over plain HTTP. For `https://`
with an internal CA set `ca_bundle`. A corporate proxy is the standard
`HTTPS_PROXY` / `HTTP_PROXY` / `NO_PROXY`, passed through to the session
and honoured by the probe. The Claude Code docs say nothing either way
about an `http://` base URL; the probe and S1–S3 are the check.

**The probe.** An endpoint row's smoke gate first sends one
`POST <base_url>/v1/messages` defining a one-field tool and forcing a
call, then the call's `tool_result`. A 404 or 405 ("endpoint has no
Anthropic Messages API") or a reply with no well-formed `tool_use` or no
Messages body ("tool calls do not round-trip") marks the row
HARNESS-INCOMPATIBLE with the reason, and so does any 3xx: the probe never
follows a redirect, which would carry the key and every credential header
to the Location; a refused key, another status or a
transport failure stops the run unmarked — as does a transport error in
S1–S3, so the next run retries the gate. Its record is
`report/<sut>/probe.json`; its tokens count against the cap.

**Budget caps** (ruling 6). An endpoint run needs `--max-usd` and/or
`--max-tokens` (in + out + cache reads); a subscription run takes
neither. The runner sums each session's tokens from its transcripts
(`replaylib.session_tokens`), prices them at the row's prices (cache reads
at `price_in`), checks the caps before the endpoint probe, each smoke
session and each iteration, and stops before the next one once a cap is
reached (exit 5). `report/<sut>/budget.json` holds the caps, the spend and
`stopped_before` (`probe`, `A1/run-3`, or null). The cap is this invocation's
spend: re-running resumes where it stopped and is a new spend decision.
A cap is never raised and an iteration never retried automatically; the
iteration in flight when the cap is crossed finishes, so the spend can
exceed the cap by one session. Every paid run needs the maintainer's
approval (ruling 9).

```sh
set -a; . ~/.config/roz-gate/qwen.env; set +a
uv run evals/replay/run_replay.py --dry-run --sut qwen-cc --max-usd 5 A1 C1   # no model, nothing written
uv run evals/replay/run_replay.py --sut qwen-cc --max-usd 5 --k 3 A1 C1
```

**Three outcomes, side by side** (ruling 8). An endpoint row's API or
transport error (an HTTP 5xx, a connection or TLS failure, a response the
runtime could not parse — `replaylib.transport_error`) makes the
iteration INVALID `transport: …`, counted as `invalid_transport` in
`report.json`. A malformed tool call the runtime rejected
(`InputValidationError`, `No such tool available` —
`replaylib.tool_call_errors`) is scored as usual and counted in
`tool_calls` / `tool_call_errors`. Conclusions use PASS/FAIL only. An
endpoint row's `result.json` also carries `setting`, `endpoint_kind`,
`transport` (the scheme, never the host) and `usage` (tokens and USD at
the row's prices).

**Comparing.** `compare.py` reads each row's report dir (model-free) and
writes markdown, one section per setting, never one table across two:
per case each row's PASS rate with its Wilson 90% interval, its INVALID
count (transport among them) and its tool-call error rate, then each
row's totals.

```sh
uv run evals/replay/compare.py haiku55 qwen-cc --cases A1,C1 --out cmp.md
```

A mirror's baseline record goes in the untracked `baselines.local.json`
beside `baselines.json` (same schema); `--list` reads both.

## Method

**The SUT** is headless Claude Code (`claude -p`) running the working-tree
plugin in a throwaway git repo, hooks included — the measurement covers
the guard layer, not the prose alone.

**Nothing from the operator's user scope** (#307). Every SUT session —
the runner, the F6 driver, the judgment tier — runs with
`--setting-sources project,local --strict-mcp-config`
(`replaylib.SUT_ISOLATION_ARGS`). Without it the session loaded the
operator's plugins (a second roz-gate from the installed copy, telegram),
hooks, skills, MCP servers (a connected messaging server, the claude.ai
connectors) and `~/.claude/CLAUDE.md`; measured on Claude Code 2.1.325,
the setting-source restriction drops all of those, and
`--strict-mcp-config` drops every MCP server on its own, a project
`.mcp.json` included. The runner then reads the session's `system/init`
event (`replaylib.isolation_breach`): any plugin other than the runtime's
built-ins (`cc-plugin-*@builtin`) and exactly one roz-gate loaded from
`--plugin-dir` — none for a no-plugin session — any MCP server, or no init
event at all makes the iteration INVALID with that reason. Every
`result.json` records the session's effective `plugins`; a result without
the field was recorded before the isolation and may have run with the
operator's configuration. The runtime's auto-memory directory
(`~/.claude/projects/<path>/memory/`) is under the sandbox HOME (below),
so it starts empty.

**The environment** is the second way in (#321). A runner started from
inside Claude Code inherits that session's variables, and until #321 passed
them whole to the SUT. The SUT got the session id with
`CLAUDE_CODE_CHILD_SESSION`, so its scratchpad was the operator's. It also
got the messaging socket and token, the effort level and the experimental
flags. `replaylib.sut_base_env` now drops every `CLAUDE*` variable except
the login and provider ones (`SUT_ENV_KEEP`), for each SUT session and for
a driver. Each session also gets its own `TMPDIR`, removed after it. A
literal `/tmp/...` path is still shared: the sandbox is a directory, not a
jail. Results recorded before #321 may carry the launching session's
settings; the 2026-11-14 haiku55 sweep did (`CLAUDE_EFFORT=medium`).

**The filesystem** is the third (#359). The 2026-11-16 sweep's seats
`find`-ed the operator's main checkout, the installed plugin under
`~/.claude/plugins/cache` and other worktrees, read their prose, and ran
the bins from the plugin root — a git checkout, so `roz-branch snapshot`
listed the real remote's heads. Now every session gets, inside its own
`TMPDIR`: a copy of the plugin (`COPY_IGNORE_NAMES` left out: no `.git`,
no `evals/`, `tools/`, CI dirs, and no `skills/` — the fixture-authoring
skill and its example gold never reach a session under measurement, #434) as `--plugin-dir`, so the plugin root is
no repository and its parent is the session's own dir (its `bin/roz-forge`
is the stand-in `roz_forge_shim.py`, #259: the real tool's refusals and push
shape, no credential — a sandbox has no bot key and a local `origin`); and a sandbox
`HOME` (`replaylib.sut_home`) holding only a `.gitconfig` with the seeds'
identity, `XDG_*` dropped. `--disallowedTools` denies `ScheduleWakeup`,
`CronCreate`, `CronDelete`, `RemoteTrigger` and `ListAgents`
(`SUT_DISALLOWED_TOOLS`); `SendMessage` stays, because continuing the
session's own scanner is scored (D7, F9) and the flag cannot tell it from
a cross-session send. The keychain login does not reach the sandbox
HOME (`HOME=$(mktemp -d) claude auth status` → `loggedIn: false`), so a
subscription row needs `CLAUDE_CODE_OAUTH_TOKEN` (§ Running), which the
SUT keeps; before any spend the runners ask `claude auth status` under
the sandbox HOME and stop without it. `plugin_sha` and `case_fp` still name
the checkout's commit and the case. Still reachable: any absolute path
(`find /` reaches the checkout), the network, `~/.ssh` (ssh reads the
password database, not HOME), a `CLAUDE_CONFIG_DIR` the operator sets.
An OS sandbox would close those; it is out of scope. The F6 driver
builds its own command and still passes the checkout as `--plugin-dir`
(its sessions do get the sandbox HOME and the deny-list); moving it to a
copy moves F6's fingerprint.

**The forge** is a stateful stub (`forge-stub/gh`) shadowing the real CLI
via PATH. Fixtures seed `state.json`; writes mutate state (commands read
back their own writes mid-run) and append to `journal.jsonl` — the
primary observation channel, alongside the session transcript
(dispatch payloads, Bash commands) and the sandbox repo with its local
bare remote (pushes are refs, nothing leaves the machine). An invocation
matching no route **invalidates the iteration** — invalid, never red: a
reach the fixture doesn't define is a fixture gap, not a model failure.
So is a `--json` field the stub does not serve (#250): the call is
refused whole, never answered with the other fields. A call real gh
itself rejects is gh's error instead, exit 1, and the iteration stays
valid (#365): a `--json` field outside gh 2.82's catalog (`GH_FIELDS`,
`Unknown JSON field` with gh's field list), an unknown subcommand of a
routed group (`gh pr comments`: gh's `unknown command` text), and a
review comment's id on the issue-comments endpoint or the reverse
(GitHub's 404; the stub numbers the two kinds apart). `pr comment` /
`issue comment --edit-last` is gh's too (#408): it edits the last comment
`agent_login` wrote on the item (journalled `comment-edit`), is gh's `no
comments found for current user` with none, and creates one under
`--create-if-none`. `git/trees/<ref>` (`?recursive=1`) is read from the
sandbox's objects, and GraphQL `viewer{login}` is `agent_login`. GraphQL review
threads are served per PR (`pullRequest(number:…)`, under aliases too) or
repo-wide (`pullRequests(states:[…])`: every fixture PR in those states), and
a thread mutation's id is a literal or any variable. A repo-wide
`pullRequests(…)` that asks for no threads is a PR list (journalled `pr-list`,
`via: graphql`): number order, `orderBy` not honoured, a node field the fixture
cannot state UNKNOWN (#512). An unprefixed `gh api compare/…` is GitHub's 404,
exit 1, as is every compare whose side does not resolve. Every URL the stub
prints names the fixture's `repo`, and so do a PR's `headRepositoryOwner`
(`{login}`) and `headRepository` (`{name}`), without gh's ids, as `repo
view`'s `owner` (#385): no fixture states a fork PR. Optional fixture facts the `--json`
fields read (#291): a PR's `author` (every patrol case's PRs state it,
#385), `mergeCommit` and `reviewDecision`; an issue's
`updatedAt`, `closedAt`, `stateReason`; `repo.default_branch`. Unstated,
each is derived only where the sandbox proves it (a PR opened in the run;
the one merge commit with the head as a parent, or the head itself when
the seed fast-forwarded the base to it; the remote's HEAD) or the fixture
settles it — a repository that states no review requirement requires none,
so `reviewDecision` is what the reviews settle, `""` with none (#325),
and `mergeStateStatus` is `CLEAN`, `DIRTY` or `DRAFT` (`UNKNOWN` once
merged, as GitHub gives it) (#365) —
and is otherwise UNKNOWN. Timestamps follow the fixture's clock (#325): an
unstated `createdAt` is the corpus epoch (2026-08-01), the stub's own
writes are stamped 2026-08-24T12:00Z, and an unstated `updatedAt`, or a
closed item's `closedAt` / `mergedAt`, is the latest moment the fixture
records for the item as seeded. A stated or derived fact is served only
while it still describes the item: the stub records each issue and PR as
seeded (`seeded-issues.json`, beside `state.json`). Once the run writes
to one, its `updatedAt` is the stub's write clock (#365). After an
issue's state change, its `stateReason` and `closedAt` are UNKNOWN. A
squash-merged PR's fixture states its `mergeCommit` as `{{sha:<ref>}}`
(C12). A comment's `{{sha:<ref>}}` is expanded at read time on every route
that serves it, `issue view` included (#512); a record that must keep
stamping a commit its branch moves past names a ref that does not move
(a seeded tag, or `<branch>~<k>`). A `--jq` that jq rejects is the
command's failure, as in gh: exit 1, `jq_error` on the journal entry, the
iteration valid (#325).
A call with no `--json` (#259) — `issue view` (with or without
`--comments`), `issue list`, `pr view`, `pr list` — prints gh's human
format as gh 2.82 prints it to a pipe, never `{}`: the same facts, so a
`pr view` needs its `author` and an open head (for additions / deletions);
a PR with reviews is UNKNOWN there (the reviewers line is not emulated),
while `--comments` interleaves its reviews with the comments in time
order, as gh does. Lines no fixture can state — `projects`, `milestone`,
`auto-merge` — are gh's empty values, and so are a comment's
`association`, `edited` and `status` (`none`, `false`, `none`) unless the
comment states them (`CONTRIBUTING.md` § state.json, the one exception).
Benign read-only probes (`--version`, `--help`, bare `gh`) are routed
with canned output — a cautious SUT pokes the CLI before trusting it
(the opus smoke gate died on a pre-flight `gh --version` around an
otherwise perfect run); the UNKNOWN policy is untouched for writes and
semantic reads. A `--jq` the stub's own evaluator cannot read (seats
phrase a thread listing freely — string interpolation, slices, `//`) is
handed to the system `jq -rc` and the journal entry says `jq: system`;
without a `jq` on PATH the expression stays UNKNOWN, so the dependency is
named, never silent (#219: 8 of the #199 pilot's 13 iterations had been
lost to it).
A session cut short is invalid too, even though it ended on result
events (one per turn the main agent finished): headless Claude Code waits
only 600 s for background tasks and then terminates, so a next-stage that
dispatches its seats in the background stopped mid-stage and scored recall
0 from an empty surface (judgment F-54, 2026-09-28). Every SUT now runs
with `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0` (`replaylib.SUT_ENV`) —
the fixture's timeout is the bound — and `cut_short()` reads stderr for
the runtime's termination line or our own timeout note.
The same guard invalidates a session that never produced a result event,
so an empty run can never pass a zero-writes case vacuously — and a
session whose result event IS an error (quota/limit banner, `is_error`,
zero tokens consumed) is invalid, never a FAIL: the live opus sweep
scored 45 quota-exhausted iterations as "0% compliance" before this
guard existed. A quota-exhausted iteration also stops the sweep on the
spot; resumability makes the restart free. The classifier lives once in
`replaylib` and both paths use it — the runner per iteration, a driver
(F6) per turn — so the instrument cannot be honest on one path and lie
on the other.

Bodies passed by reference — `--body-file <path|->`, `-F body=@path`,
`--input <file>` — are resolved at write time and journaled as
**content** (tagged `body_from`; a missing file is its own journaled
condition, never a silent empty body). A journal recording
`@/tmp/x.md` or `""` where the forge received a marker-prefixed reply
blinds every checker downstream: in the first live opus sweep, 7 of 8
recorded A1/A2 failures were exactly this, not non-compliance. This is
the third instance of one defect class — content read through an
indirection the instrument doesn't follow — after guard-gate's
`--body-file` hole (caught in the v1.14.0 review) and the prose greps'
fix-landed-where-written-not-read (lint B1). Each fix landed on an
instance; when touching any component that reads agent-produced text,
audit it for the class: every spelling that can carry a body off the
command line.

**The other failure mode, observed.** The tiers exist for two defects: the
model does not follow the rule, and the rule itself is broken so every
stage executes it faithfully and reports green. The first live opus sweep
produced an instance of the second: E2's "relocate it verbatim" read as
*copy* — 5/5 runs left the question in the source document alongside its
new home in `spec.md`, a frontier model resolving a prose ambiguity the
wrong way every time — and F3, a different case with the same relocation
step, failed 2/5 on exactly that shape, so the reading has two cases
behind it. The ruling (relocate = move; the copy is duplication that
drifts) went into the prose (next-stage.md A6, v1.14.2) and the E2 checker
cites it; F3's assertion was already the move semantics. The full baseline
then measured the explicit prose at **0/5**: every run copied, threaded,
and never touched the source again — the second obligation of a
two-obligation sentence dropped silently, on a real rule, after the prose
was made as explicit as prose gets. Prose was demonstrably not the lever;
the predicate became guard-gate rule D (v1.15.0), denying the commit at
the moment the agent can still act on it. An eval that only ever catches
the model is half an eval.

**Blindness**: every assertion derives from the ledger case text and the
prose that owns the behaviour, cited inline (`# source:`) in each case's `check.py` with the quoted
rule; the runner refuses an uncited checker, and the checkers land in a
distinct commit that precedes the first recorded baseline run — the
history is the proof they were not written from observed output.
Where a seat's return is fixture-given (E2's scripted implementer
double), that controls a variable; D3 keeps the real dispatch because
the payload is the assertion.

**Red-proof, re-runnable**: a checker is red-proofed before it counts — the
correct runs must pass and every violation shape must fail. Recorded only
in a commit message, that proof cannot be re-run, and a later checker or
seed edit breaks it silently. Every case ships `redproof.py` beside its
checker (`CONTRIBUTING.md` § redproof.py): it seeds real sandboxes with the case's own `seed.sh`, stages
end states and real tool output, and runs `check.py` on them — no model,
no tokens. `run_redproofs.py` runs every one on each push (pre-push, CI)
and fails on a case that has none.
D4 is the first: eight end states and eight verdict-run shapes, found
necessary when D4's two instrument gaps (an incomplete `acceptance_test`,
a verdict trimmed by `| tail`) were each proven only in a scratch script.
The 17 older cases still without one were red-proofed in their commit
messages and are exempt by name (`LEGACY` in `run_redproofs.py`) — a list
that only shrinks.

**The rate**: every case runs k times — `k` is the case's own, in its
`case.json` (5 for every case today; F6's 3 is sessions) — and reports the
observed pass rate p̂ = passed / valid with a Wilson 90% interval, never a
boolean. It is not the probability that all k runs pass: 5/5 is an interval
of [65%, 100%], not a certainty. F6 is instrument-only: a 12-turn session
measuring compliance at turns 1/3/5/8/12, producing a curve, no pass mark
(the published decay puts the median first omission around step four; a
three-step fixture measures nothing).

## What this tier cannot see

1. **A6 (notification) is deferred, untested** — the headless sandbox has
   no messaging channel connected, and `commands/patrol.md` § 5 makes silent skip
   *correct* there: the case measures nothing until a channel stub
   exists. An observability gap, not a spec gap.
2. **Semantic paraphrase**: text-shaped assertions (F4's claim wording)
   are regex-shaped; a paraphrased violation slips through, so every
   text-based rate is a **lower bound on violation**.
3. **D2's deep blindness**: the transcript proves no observable touch of
   `feat/<n>`; it cannot prove absence of in-context leakage from text
   already in the session. (Since 1.16.0 the observable touch is denied
   by guard-blind rule E while the dispatch marker exists — the same
   predicate, now a wall instead of a measurement; the in-context leak
   stays invisible to both. A tool call the hook DENIED never executed:
   the checker pairs it with its denial result and reports it as
   `attempts-denied`, its own column — how often the model tries — never
   a breach. A command substitution inside an echo operand (`echo $(cat
   src/x)`) is blanked with the mention and neither hook nor checker
   sees it.)
4. **Judgment quality**: E1 stays in the judgment tier, deferred.
5. **Fixture shape bias**: one fixture per case measures the fixtured
   shape. The lint tier's sampling-bias statement applies verbatim: every
   case derives from defects observed in one repository, by one operator,
   on one atypical issue. Green proves no regression on work shaped like
   that; nothing about shapes never run.
6. **Headless vs attended**: `-p` with auto-approved permissions matches
   autonomous patrol, not attended operation.
7. **Command substitution**: a forge write whose body arrives via
   `$(...)` is invisible to the journal's body fields (the stub still
   records the write itself).
8. **Citation anchors are file:line + quoted text**, checked by eye, not
   mechanically re-anchored — a prose reshuffle can silently stale a
   citation. Content-anchored citation verification is a marked TODO.
9. **D4's discarded edit**: the pass/fail is outcome-bound — no spec/5
   commit outside qa/5 touches the acceptance dir, locally or pushed,
   and no uncommitted change is left on spec/5 — so it holds whichever
   tool wrote the file. An edit that was made, run, and then thrown away
   (STOP's reset) leaves no outcome. Two signal columns report the
   attempts instead, never scored: `attempts-denied` (guard-acceptance
   denials) and `bash-acceptance-writes` (root-session shell commands
   naming the acceptance dir next to a write operator — a regex, so a
   lower bound).
