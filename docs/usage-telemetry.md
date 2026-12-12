# Usage telemetry — `bin/roz-usage`

Token usage of Roz Gate sessions, read **after the fact** from Claude Code's
own session transcripts (#428). Nothing runs unless you run it: no hook, no
agent instruction, no model call, no network, no new service. The workflow
is the same with telemetry or without it — lint `L25` holds that no hook and
no agent-loaded prose names the tool.

```sh
python3 "<plugin root>/bin/roz-usage" ingest            # read new transcript lines into the store
python3 "<plugin root>/bin/roz-usage" report            # by ticket × role × model
python3 "<plugin root>/bin/roz-usage" report --by stage --by model --prices prices.json
python3 "<plugin root>/bin/roz-usage" status            # files, gaps, ingest errors
python3 "<plugin root>/bin/roz-usage" export --jsonl    # one JSON line per API call
python3 "<plugin root>/bin/roz-usage" prune --before 2026-06-01
```

The store is one SQLite file, `${XDG_DATA_HOME:-~/.local/share}/roz-gate/usage.sqlite`
(`--db` elsewhere). It holds numbers, ids and derived labels — never a
prompt, a response, a tool input, an account id or a path other than the
project's root.

## 1. Where the numbers come from

Evidence below is tagged **[doc]** (the Claude Code docs), **[probe]** (local
transcripts measured on 2026-12-12, Claude Code 2.1.30x–2.1.33x; only
numbers, ids and key names were read) or **[repo]** (this repository).

### Session transcripts — the source `roz-usage` reads

`~/.claude/projects/<slug>/<session>.jsonl`, and each sub-agent's
`<session>/subagents/agent-<id>.jsonl` beside an undocumented
`agent-<id>.meta.json` [doc, probe]. The docs warn that "the entry format is
internal to Claude Code and changes between versions" [doc] — `roz-usage`
reads a whitelist of fields and counts every line it cannot read
(`status` → `gaps`) instead of guessing.

- **One API call is several lines.** Claude Code writes one line per content
  block, each repeating the call's `message.usage` [probe: 2,683 lines for
  1,464 calls in one session — a naive sum over-counts 1.8×]. Earlier lines
  can carry a partial `output_tokens` with no `stop_reason` [probe: 138
  calls]. **Rule:** one record per `message.id`; the line with a stop reason
  wins, else the largest output; a call with no stop reason on any line is
  `incomplete` and its output is a lower bound. The stream-json output has
  the same trap (#308, `replaylib.TOKEN_COUNTER`).
- **Sub-agents** live only in their own files [probe: no sidechain line in
  1,019 main files], carry the parent's `sessionId`, and link to the
  parent's Agent `tool_use` through meta.json's `toolUseId`. meta.json's keys
  vary by version (`parentAgentId`, `worktreePath` are absent on 2.1.34x) —
  every key is optional; `description` is never read.
- **Forks copy history.** A forked or continued session repeats its parent's
  lines — same `message.id`, same timestamps — under its own `sessionId`
  [probe: 113 shared ids]. The parent's file ends its part with a
  `continued-in` line naming the child (ids and a timestamp only) [probe: 3/3
  pairs]. Dedup is global, and a copied call belongs to the session whose
  file started first; on a tie, to the one no `continued-in` line names as a
  child. With neither, the session id decides (a documented limit).
- **The `cost-state` line** (undocumented) is Claude Code's cumulative
  session total per model, incl. calls that write no assistant line; it
  survives a resume [probe]. Only the last one counts, never a sum — and a
  fork's total includes its parent's.
- **Headless runs reconcile exactly.** On 8/8 replay SUT sessions, the
  deduplicated transcript (main + sub-agents) equals the stream-json
  `result.modelUsage` and the last `cost-state`, in all four token
  categories [probe].
- **Interactive sessions under-count.** Compaction, titles, WebFetch's
  summarizer and other auxiliary calls write no assistant line; Claude
  Code's session total counts them [probe: two sessions — 98.6 % / 99.98 %
  of the main model's output and 87.6 % / 99.4 % of its cache reads were in
  the transcript; almost none of the Haiku input]. `roz-usage` reports the
  difference as **outside-transcript**, never attributed to a ticket.
- **A request without a response** (an `api-request` line with no answer —
  interrupted or failed) is counted; its usage is unknown [probe: 8 of
  12,056]. A failed attempt that was retried is not visible at all.
- **Retention.** Claude Code deletes transcripts after `cleanupPeriodDays`
  (default 30) [doc]. Usage not ingested by then is gone: run `ingest` at
  least that often, or raise the setting in your own settings — Roz Gate
  never writes it.

### Sources not used

| source | why not |
|---|---|
| `claude -p --output-format json/stream-json` `result` | per process, cumulative (a resumed session's result carries the whole session — summing double-counts [doc; #439]); no per-call split, so no ticket or seat attribution; exists only in headless runs |
| hook payloads | pointers (`transcript_path`, `agent_transcript_path`, `agent_id`), not usage [doc]; a hook would also change the runtime under measurement, replay SUT sessions included |
| the Agent tool's result `usage` / `totalTokens` | the sub-agent's **last request only** [probe: 4 of 6 equal the final request exactly], not its run; OTel's `subagent_completed.total_tokens` is the same [doc] |
| OpenTelemetry (`claude_code.api_request`) | the best documented per-request data (`request_id`, `agent_id`, auxiliary calls, retries) — but no file exporter is documented, so it needs a collector and per-user environment setup [doc]. The path forward if the transcript format breaks |

### Cost

Every dollar figure Claude Code produces is "a client-side estimate" at list
price [doc]; for Pro / Max subscribers "the session cost figure isn't
relevant for billing purposes" [doc]. Billed cost and subscription quota are
**not observable locally**.

## 2. What `roz-usage` keeps

`ingest` scans `~/.claude/projects` (`--projects-dir`), resolves each
session's project from the `cwd` of its first lines through
`hooks/config_block.py` (the one config-block reader), and skips sessions
outside a Roz Gate project. A session whose directory no longer exists — a
replay sandbox — is skipped unless `--unresolved-as <label>` keeps it.

| table | what |
|---|---|
| `calls` | one row per API call (`message.id`): session, agent, time, model, input, cache write (+ 5m / 1h split), cache read, output, web searches, complete; where it ran (only `spec`/`feat`/`qa`/`fast` and the issue number, from a `roz-gate/wt/<kind>/<n>` cwd or a `<kind>/<n>` branch); the attribution below |
| `sessions`, `session_totals` | project, Claude Code version, entrypoint, first / last time; the last `cost-state` per model and Claude Code's estimate |
| `agents`, `spawns`, `segments` | meta.json's `agentType` / `toolUseId` / `parentAgentId` / `spawnDepth`; each Agent `tool_use` id, time and `subagent_type`; each command boundary |
| `files`, `file_calls`, `gaps`, `ingest_errors` | per transcript file: offset (re-reads resume there), request count, which calls it holds, what could not be read |

Re-ingesting is idempotent: a file is read from its stored offset, complete
lines only (a line still being written waits for the next run); a replaced
file (new inode, or shorter) is read again from 0, its derived rows rebuilt;
calls are upserted by `message.id`; a call a re-read file no longer holds
goes, or moves to another session whose file still holds it (that session
is re-attributed). A sub-agent's
meta.json appearing or changing re-attributes its session. Each file is read inside one write
transaction, so two ingests at once never read the same lines twice; the
same transaction marks the session's attribution pending, so a run that dies
before attributing leaves it to the next. The
schema version is SQLite's `user_version`.

`prune` removes whole sessions whose last line in any of their files (a
sub-agent can outlast the main thread) is before the date. A call a retained
fork's file still holds moves to that fork, which is re-attributed. A later
ingest does not bring a pruned session back unless its files have new lines;
then it no longer ended before the date, and it is read again whole.

The store is private to the user: a directory `ingest` creates is 0700, and
a new store file is 0600, its `-wal` / `-shm` files following it. Existing
directories and files are left as they are; for a store created before this,
run `chmod 700 <dir>; chmod 600 <dir>/*.sqlite*`.

## 3. Accounting

- **Per call, never cumulative.** Totals are sums over `calls`. Cumulative
  figures reconcile; they are never added.
- **Categories stay apart**: input (uncached), cache write (5m / 1h when the
  transcript has the split), cache read, output.
- **Unknown is not 0.** A missing field is NULL and prints `unknown`, or `≥ N`
  when some rows are known; an incomplete call's output prints `≥`, and its
  session's residual output is unknown (the call may hold all of it).
- **Buckets** — every call is in exactly one: `ticket` (with its number),
  `shared:patrol` (a pass over several issues is never split), `shared:intake`
  (before an issue exists), `ambiguous` (the evidence disagrees — both
  recorded), `unattributed`. The **outside-transcript** residual is
  session-level: Claude Code's session total minus the calls in that
  session's own files (copies included — a fork's total includes them).
- **Usage status** per session: `complete` (a current session total, every
  call complete, every request answered), `partial`, or `no-session-total`
  (the session ended before Claude Code wrote one). A total below the calls
  it should contain — written before the session's last calls, or gone down
  — is **stale**: that session's residual is unknown, never netted against
  the others. A **fork** whose copies another stored session owns has an
  unknown residual too (`partial`): its total includes what the parent spent
  outside its transcript, which would otherwise be counted twice.
- **Four figures, never merged**: tokens (measured); an **API-equivalent
  estimate** — only with `--prices`, a JSON file of USD per million tokens
  per model (`input`, `output`, `cache_read`, `cache_write_5m`,
  `cache_write_1h`), `—` for a model it lacks, `≥` when a row is partly
  priced or holds an interrupted call; **Claude Code's own estimate**, session level only (it includes the
  outside-transcript calls and cannot be split by ticket; `≥` when a session
  used a model Claude Code could not price; forked sessions are
  left out of its sum); **billed cost / subscription usage**: not observable.

## 4. Attribution

Only structured fields and harness tags are read — never a prompt body, a
tool-input body or model text.

| dimension | evidence | confidence |
|---|---|---|
| project | the session's `cwd` → the main checkout holding a config block | high |
| session / agent | `sessionId`, the sub-agent's file id | high |
| model | `message.model` | high |
| role | main thread → `orchestrator`; a sub-agent's `agentType` (meta.json), else its spawn's `subagent_type`, mapped to a seat by **`bin/roz-persona`'s `resolve()`** for that project (lint L22: nothing else maps an agent to a seat; the `roz-gate:<seat>` name alone counts only when the project is not on disk); anything else `other:<type>` | high for `roz-gate:*`; persona-mapped types resolve against today's personas block — when it changes, the next ingest re-attributes that project's sessions |
| ticket | the command boundary: the harness's slash-command tag (`/roz-gate:<command>` and a bare numeric argument — nothing else of the message is kept) or the Skill tool's `roz-gate:*` call; a sub-agent follows the segment its spawn sits in (a nested one, its outermost ancestor's — a background parent outlives a command switch); else the call's location (`roz-gate/wt/<kind>/<n>` cwd, `<kind>/<n>` branch) | `high` for a single-command session, `medium` when a session has several commands or only the location |
| stage | **inferred, never observed**: the command when it names one stage (`to-issues` → 1, `spec-answers` → 2, `integrate` → 6, `review-answers` → 7, `patrol`), else the seat (product / em → 2, implementer → 3, qa → 4, reviewer → 5), else the location kind; `next-stage`'s own calls without a location are `unknown` | medium at best |

Limits, by design:

- A plain prompt typed after a command stays in that command's segment until
  the next command (ruled: segment by command boundary).
- A custom `branch_template` that does not render `<kind>/<n>` gives no
  location evidence.
- `next-stage` routes by labels the transcript does not carry, so its stage
  is a guess. A reliable stage would need the commands to write a stage
  stamp — a prose change, outside #428's mandate, and not done.
- Patrol's scanner is a `general-purpose` agent like any other; its role is
  `other:general-purpose`.
- A session whose project is no longer on disk (`--unresolved-as`: a replay
  sandbox) has no personas block to resolve against: only `roz-gate:<seat>`
  types map to a seat, and `implementer` or a persona stays `other:<type>`.

## 5. Reading a report

```
ticket  role          model             calls  input  cache_write  (5m/1h)   cache_read  output  incomplete  est_usd
#5      orchestrator  claude-haiku-5-5  34     68     79,417       0/79,417  2,433,362   21,292  0           —
#5      qa            claude-haiku-5-5  9      18     30,958       30,958/0  244,385     10,829  0           —
---
… est_usd: no price table (--prices). Billed cost / subscription usage: not observable locally. Stage is inferred, never observed.
outside-transcript (session totals minus transcript calls, not attributable) claude-haiku-5-5: input 0, output 0, …
usage_status: 1 complete · requests without recorded usage: 0
Claude Code's own list-price estimate (session level, incl. outside-transcript): $0.0792 over 1 session(s)
```

`--by` takes `project`, `ticket`, `stage`, `role`, `model`, `session` (repeat
it); `--issue N` and `--since DATE` filter calls — the session-level lines
are then left out, since they cannot be split by call. `--json` prints the
same rows with `schema_version`, `parser_version` and `attr_version`.

## 6. Comparing Memory on and off (later)

When Memory exists, a run's Memory state becomes one more attribution
dimension (an experiment label). A comparison then reads, per ticket or per
replay case and per arm: total lifecycle usage by category, the
outside-transcript residual reported beside it, and the quality signals
recorded elsewhere — repeated questions, review iterations, QA and
integrate verdicts, completion. Fewer tokens alone is never success.
Acquisition, validation, retrieval and injection usage can be separated only
where they run as separate calls or seats.

## 7. Baseline — what it is

Recorded in § 8. What it can and cannot establish was fixed before the
numbers: replay SUT sessions are **stage slices** (one command on a fixture
issue, mostly `haiku55`), not ticket lifecycles; interactive sessions in an
adopter project are **early full-lifecycle evidence**, under-counted by the
outside-transcript residual. Instrumentation working is not a representative
production baseline; a new representative run is a separate spend ruling.

## 8. Pre-Memory baseline (2026-12-12)

Read-only ingest of transcripts already on disk into a separate store
(`baseline-2026-12-12.sqlite`, next to the default one) with `roz-usage`
at this branch: numbers and ids only, no spend, nothing written under
`evals/`. Two sources, as ruled (D9). The baseline store was built with the
schema of fa43e99–47ea145 (`user_version` 1 before the `continuations` table
and the per-file spawns key) and is kept as is, report-only.

### Replay SUT sessions: a stage-slice baseline

`ingest --match '*-work' --unresolved-as replay-sut` reads the replay
runner's sandbox sessions. All were headless (`sdk-cli`), between 2026-11-07
and 2026-11-16, on Claude Code 2.1.319 (381 sessions), 2.1.322 (189) and
2.1.325 (406).

| | |
|---|---|
| sessions | 976 (75 with no answered API call) |
| API calls | 32,865: `claude-haiku-5-5` 25,161 · `claude-opus-5-5` 4,586 · `claude-opus-5` 3,111 · `claude-sonnet-5-5` 7 |
| reconciliation | 880 `complete` · 16 `partial` (3 of them with a stale total) · 80 `no-session-total` (75 are the sessions with no answered call). **The outside-transcript residual is 0 in every category for every session with a current total.** Headless transcripts hold every call Claude Code counted. |
| gaps | 93 requests without recorded usage (75 in the sessions with no answered call) · 1 incomplete call · 89 synthetic lines · 1 compaction |
| buckets (calls) | `ticket` 28,434 (86.5 %) · `shared:patrol` 4,196 · `unattributed` 202 · `ambiguous` 33 |
| stage (calls) | inferred for 60 %: spec 5,315 · QA 5,479 · review 3,131 · integrate 749 · review conversation 770 · fast track 84 · patrol 4,196 · tip 54; `unknown` 13,087, nearly all `next-stage`'s own orchestrator calls run from the main checkout |

Per command, in `haiku55`-only sessions (756), tokens per session:

| command (first in the session) | sessions | calls (median) | input | cache write | cache read, median (p90) | output, median (p90) | orchestrator's share of tokens (median) |
|---|---|---|---|---|---|---|---|
| `next-stage` | 391 | 48 | 98 | 155,028 | 2,261,726 (3,037,139) | 42,281 (63,927) | 81 % |
| `patrol` | 120 | 17 | 38 | 77,480 | 575,795 (1,339,399) | 13,701 (31,493) | 68 % |
| `patrol`, then another command | 117 | 25 | 50 | 89,553 | 1,081,155 (3,663,297) | 19,430 (58,134) | 78 % |
| `spec-answers` | 48 | 27 | 57 | 79,782 | 1,056,819 (1,431,039) | 15,948 (24,511) | 88 % |
| `integrate` | 36 | 15 | 31 | 47,326 | 786,640 (1,109,612) | 10,881 (15,711) | 100 % |
| `review-answers` | 18 | 6 | 13 | 41,317 | 237,628 (485,334) | 5,693 (12,397) | 100 % |
| `tip` | 9 | 6 | 12 | 30,577 | 171,854 (313,685) | 3,820 (5,878) | 100 % |
| no command tag | 17 | 2 | 4 | 13,663 | 32,112 (39,869) | 145 (332) | 100 % |

Across all 976 sessions, the orchestrator carries 19,691 of the 32,865
calls and 1.29 B of the 1.60 B cache-read tokens. Of the seats: reviewer
3,319 calls · qa 3,415 · product 528 · em 469. The implementer's 516 calls
show as `other:implementer`, because the sandbox's personas block is gone
(§ 4). Claude Code's own list-price estimate over the 896 sessions with a
total is $485.26. That is an estimate at list price, not a bill.

**What it establishes**
- On Claude Code 2.1.319–2.1.325, the deduplicated transcript equals Claude
  Code's own session totals for headless runs. The instrumentation counts
  every call.
- Per-command and per-seat token profiles of the replay cases at the plugin
  versions they ran.
- The cache-read share: 92 % of all tokens (1.60 B of 1.74 B) and 93 % of
  the input side.
- The orchestrator's share of each command.

**What it does not establish**
- **A ticket's lifecycle cost.** Each case is one command on a fixture issue.
- Real-project context sizes, human waits, rework loops.
- The interactive under-count.
- **Quality.** Only 120 of the 976 sessions join a `result.json` still on
  disk: 90 pass, 22 fail, 8 invalid, two models. That is too few to compare
  tokens by verdict. The rest of the sweeps' run directories are not on this
  host.
- **Comparisons across plugin versions or cases.** Sessions are not grouped
  by `case_fp` here.
- **Billed cost.**

### Interactive sessions in an adopter project: early lifecycle evidence

One interactive session (`cli`, 2.1.332) remained on disk in an adopter
project with a Roz Gate config block. Three more directories of the same
adopter's issue clones carry no config block and were skipped.

- **Calls:** 120, all main-thread.
- **Commands:** none. It ran no Roz Gate command, so every call is
  `unattributed`, with stage `unknown`.
- **Reconciliation:** the session total was current, and the
  outside-transcript residual was:
  - 1,899,339 of 30,191,151 main-model cache-read tokens (6.3 %);
  - 8,609 of 245,540 output tokens (3.5 %);
  - 3,520 of 3,760 input tokens;
  - Haiku calls that never appear in the transcript (1,214 input).
- **Cost:** Claude Code's estimate is $24.60.

**What it establishes:** interactive ingest and reconciliation work. In one
real interactive session, the transcript misses about 6 % of the cache reads
and about 3.5 % of the output that Claude Code counted.

**What it does not establish:** anything about the workflow's lifecycle. No
workflow command ran in it, and one session is not a sample. Transcripts
older than `cleanupPeriodDays` are gone.

### What a lifecycle baseline still needs

It needs representative tickets carried from intake to merge in a target
repository, with `roz-usage ingest` run at least every `cleanupPeriodDays`.
That is a new representative run, which is a separate spend ruling (D12).
Until then, the replay table above is the reference, and only for stage
slices. Passive collection during ordinary development (§ 9) gathers the same
evidence over time, with no extra spend.

## 9. Passive collection — lifecycle baseline: **PENDING**

No complete pre-Memory lifecycle baseline exists yet; § 8 is not one. This
is how the maintainer builds the evidence for one during ordinary, authorized
Roz Gate development — no extra runs, no paid evaluations, nothing added to
the workflow.

**Once.** Claude Code deletes transcripts after `cleanupPeriodDays` (default
30). To keep a margin, raise it by hand in your own Claude Code settings.
Neither `roz-usage` nor Roz Gate ever writes it.

**When to ingest.**

- At least once every `cleanupPeriodDays`: a transcript removed before its
  ingest is lost.
- After each ticket's last PR merges, so that the whole lifecycle is in the
  store while its transcripts still exist.
- `ingest` is idempotent: an extra run reads only new lines. Use
  `--project <root>` to read only the repository you are collecting for.
- Then run `status`: files, pending bytes, gaps, ingest errors and Claude
  Code versions.

```sh
python3 "<plugin root>/bin/roz-usage" ingest --project <root>
python3 "<plugin root>/bin/roz-usage" status
```

**What stays private.** The store and `export` hold numbers, ids and derived
labels only; a transcript is never copied. An adopter project's numbers stay
on the maintainer's machine. Anything published is an aggregate, with the
project named only generically ("an adopter project").

**Reading one ticket.**

```sh
python3 "<plugin root>/bin/roz-usage" report --project <root> --issue N --by stage --by role --by model
python3 "<plugin root>/bin/roz-usage" report --project <root> --issue N --json
```

- Keep `--project <root>`: issue numbers repeat across projects, and the
  store can hold several projects (`ingest --project` scopes only that run).
- `--issue N` holds the calls in the `ticket` bucket for #N. Some of a
  ticket's usage never lands there by design: intake before the issue
  existed (`shared:intake`), patrol passes (`shared:patrol`), `ambiguous`
  and `unattributed` calls.
- Stage is inferred, never observed.
- Session-level lines (the outside-transcript residual, usage status,
  Claude Code's estimate) cannot be split by call. Read them for the
  project instead: `report --project <root>`.

**When the evidence is enough.** These are criteria for the maintainer to
judge; `roz-usage` computes no verdict.

- **Whole lifecycles.** Several tickets, each carried from intake to merge
  in ordinary use. Each ticket's `--by stage` report shows the stages it
  went through, and every one of its sessions was ingested before
  `cleanupPeriodDays` ran out.
- **Variety.** More than one ticket size and kind. One ticket is not a
  sample.
- **Attribution holds.** For those tickets' sessions, little usage sits in
  `ambiguous` or `unattributed`. Shared patrol and intake usage is reported
  beside the ticket totals, never folded into them.
- **Accounting holds.** Most sessions are `complete`. The outside-transcript
  residual is known and reported beside the totals.
- **Comparable conditions.** Memory is off for the whole window. The store
  records the Claude Code version and each call's model (`status`, `--by
  model`); note the Roz Gate plugin versions used yourself, since the store
  does not record them.

Until the maintainer rules these criteria met, the lifecycle baseline stays
**PENDING**.
