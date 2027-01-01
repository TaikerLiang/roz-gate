# Roz Gate — an AI-agent development workflow, as a Claude Code plugin

![Roz Gate — no stamp, no merge](images/roz-gate-banner.png)

**[▶ Interactive guide](https://taikerliang.github.io/roz-gate/)** — the loop,
the labels, an issue's life, and "what should I do now?", in one clickable
page (EN/中).

Roz Gate turns a repository into a **role-driven, human-gated development
pipeline** run by a team of specialized AI agents: a product advocate, an
engineering manager, an implementer, a black-box QA tester, and an independent
reviewer. Agents do the work; **you make every decision that matters** — the
pipeline stops at explicit gates and cannot cross them without you.

Works with **GitHub (`gh`) and GitLab (`glab`)**, gitlab.com or self-hosted.

The forge conventions *are* the protocol —
**[protocol v1](https://taikerliang.github.io/roz-gate/protocol.html)**:
the labels, the comment markers, who holds a gate. Roz Gate is its
**reference client**: a teammate's own agent interoperates by following that
page, and a human joining a thread needs only
**[the participating guide](https://taikerliang.github.io/roz-gate/participating.html)**.

```
(1) intake → (2) spec → (2a) Q&A → (3) impl → (5) review → (4) QA → (5q) → (6) verdict → (7) merge
      ▲gate                   ▲gate                                                          ▲gate
```

## Why

A single AI assistant asked to "build and test the feature" grades its own
homework: its misunderstandings flow into the code *and* the tests, so green
proves nothing. Roz Gate splits the work across agents with strict
information walls. The QA seat works on a branch that contains the
implementation, but **hook rule E blocks reads of implementation outside the
declared test port**; QA-4 forbids adapting assertions to observed behaviour,
and the fidelity audit checks the suite against the contract before the
verdict. That suite is what the **integration verdict** is computed from. Disagreements surface as real test failures before merge, not in
production. Every open question an
agent hits stops the line and comes to you as a written, answerable thread —
agents are forbidden to guess.

## Requirements

- Claude Code with this plugin installed — 2.1.287 or later for
  `/roz-gate:config` without a model turn (earlier versions run its prompt)
  — and 2.1.289 or later for the seat pane, which needs one agent id across
  hook events (earlier versions show none, or only standby)
- `gh` (GitHub) **or** `glab` (GitLab) authenticated for the repo's host
- A git repo on that forge, with issues and PRs/MRs enabled
- A test runner invocable from the CLI
- `python3` 3.9 or later on `PATH` — the hooks and the `bin/` tools run on
  it, stdlib only. The guards fail closed: without it, every Edit / Write is
  blocked wherever the plugin is enabled
- Python ≥ 3.12 and `uv` **only to run the eval suite and dev tooling**
  (the root `pyproject.toml` covers `evals/`, `hooks/`, `tools/`; stdlib-only;
  `.venv/` is gitignored) — not to use the plugin. The hooks never depend on
  uv at runtime: Claude Code runs them through the `.sh` shims with plain
  `python3`.

**Developing the plugin itself?** A fresh clone's gates are inert until git
is pointed at them — run once:

```sh
tools/dev-setup.sh          # = git config core.hooksPath .githooks
```

That wires `.githooks/pre-commit` (naming convention) and
`.githooks/pre-push` (hook tests + lint tier + ledger check + red-proofs).
CI runs the same suites as the backstop for a clone that never did this,
and checks that a PR changing a behaviour path carries its `## Release
note` — the version itself moves only in the release PR
([docs/releasing.md](docs/releasing.md)). ruff (the
repo's one dev dependency) runs on the staged `.py` files in pre-commit and
over the tree in CI; locally it is skipped when `uv` is absent.

## Install

```
# GitHub-hosted:
/plugin marketplace add <owner>/roz-gate
# or any git host (GitLab, self-hosted):
/plugin marketplace add https://<host>/<path>/roz-gate.git

/plugin install roz-gate@roz-gate-marketplace
```

Then, inside each project you want to run the loop in:

```
/roz-gate:init
```

`init` is one-time and idempotent. It detects the forge from your git remote,
creates the labels, writes a workflow pointer + a small config block into
your project's `CLAUDE.md` (the workflow doc itself stays in the plugin, so
upgrades apply everywhere at once), **seats the agent team** — if you already
have agents you like, it links them into the fixed role seats instead of
replacing them; the rest default to the plugin's — and adds an "Idea" issue
template for mobile capture.

## The loop in one page

| Stage | Who | Deliverable |
|---|---|---|
| (1) Intake | main agent + you | one issue = one user story, with observable acceptance criteria and a `track:` label |
| (2) Spec | em + product + implementer | `spec.md` (scenarios; a `## Glossary` for any term two seats could read differently) + `technical-spec.md` (the contract), opened as the **spec CR**; an empirical claim nobody has checked is tagged `(unverified)`, and implementation does not start while one remains |
| (2a) Q&A | you + role agents | every open question a thread on the spec CR; your answers folded back into the spec — and a thread **you** open is an amendment, folded the same way; a fold may ask once — a question raised by answering a fold-raised question is `· deferred`, resolved to its recommendation at `ready-for-dev` unless you answer it |
| (3) Implementation | implementer | `feat/{n}`: code + unit tests + the test port's Given-state control points; `technical-spec.md` corrected as built, each change declared under the CR's `## Contract deviations` |
| (5) Review | reviewer | severity-graded inline threads (`blocking`/`should-fix`/`nit`/`question`) plus the `**[reviewer] · code-review**` record (`reviewed-sha`); review-clean = record current + zero threads; then the implementation lands on `spec/{n}` |
| (4) Black-box QA | qa | `qa/{n}`, cut after the implementation landed: a contract review first (`[qa]` threads on the spec CR: a contradiction, an untestable clause, a port gap, a term used against the Glossary), then test plan + acceptance suite from spec + the as-built contract only, through the port, blind by hook rule E; QA runs its suite and clears its harness — a red is a fix or a finding, never an edited assertion |
| (6) Integration | main agent | the QA branch merged locally, QA's suite runs on the spec tip as the recorded run — **the verdict**; once both CRs are merged, a later run validates the current spec tip and merges nothing |
| (7) Review | **you** + main agent | you review the spec CR (spec + code + tests + green verdict); the main agent answers your comments there and changes only what you confirm; you merge, or send it back |

**The mental model: owner, contractor, inspector.** The loop is the
time-honoured commercial structure for buying work you cannot fully watch:

| Stage | Commercial counterpart |
|---|---|
| (1) Intake | the **MOU** — intent, scope, roughly how big; no binding terms |
| (2) Spec + (2a) Q&A | **contract** drafting + negotiation rounds — each open thread a clause you settle |
| (3) Implementation | performance — the contractor builds, and files every change order it had to make to the contract |
| (5) Review | site supervision — checks workmanship, not outcomes, and signs the supervision log |
| (4) Black-box QA | the third-party inspector, once the build is handed over: reads the contract **as built**, writes the acceptance procedure from it and drives the front door — never enters the building |
| (6) Integration | **acceptance** — the procedure is run on the finished work for the record; the verdict |
| (7) Review | the walk-through: the owner inspects, asks, gets answers, has snags fixed — then signs off, or sends it back |

Two structural carry-overs give the verdict its credibility. The inspector
never enters the building: the acceptance procedure is written from the
contract as built and drives the front door only — a hook (rule E) denies QA
every read of the implementation while it works, and an assertion is never
edited to match what a run showed (the fidelity audit checks that every
expected value has an origin in the contract). And a contract ambiguity
mid-build is never interpreted by the contractor: it goes back through a
**change order** — (2a), the loop's only backward transition — while a
correction the contractor had to make is filed as a declared deviation the
supervisor reads, never a silent edit. You are the
owner throughout: you sign (gate labels, the merge) and never build. And when
the spec stage shows *your* issue missed something, the size of the miss
picks the route: the spec must cover more → open a thread on the spec CR,
it is folded in; the story changed → close the spec CR, amend the issue,
delete the old `spec/<n>` yourself (`git push origin --delete spec/<n>` — an
agent never deletes or force-pushes a remote branch) and re-apply
`ready-for-spec` — from `ready-for-dev` too, the checklist is in
`references/workflow.md` (#72); a different story → strip the labels, back to the inbox. Small
deals (`track: fast`) skip the contract and close on the MOU alone.

> **Note — the test port.** QA drives the system only through the contract.
> For an HTTP feature the contract is the API doc, so black-box testing is
> natural. A feature with **no natural external interface** — a scheduled job,
> a bot command, an internal service — still owes QA a front door: the
> implementer must ship a **test port** as part of `technical-spec.md`, a
> small, documented, stable driver the acceptance tests call instead of
> reaching into internals. Example: offer expiry runs on a schedule, so the
> port exposes `advance_clock(minutes)`, `run_expiry_sweep()`, and
> `get_offer_state(id)` — control and observation points, nothing internal.
> Its location is one line of `technical-spec.md` — `**Test port** — <path>`
> (or `none` for an API contract) — which the fidelity dispatch's marker
> copies, so the blind reviewer may read the port and nothing else under
> `src/` (#125).
> Because the port is promised in the contract at stage (2), the human signs
> the front door before anything is built; because it exposes only observable
> behaviour, the tests survive refactors and the black box stays sealed.
> Given-state is part of it: the seed/setup control points every scenario
> needs are the implementer's, and QA never touches the persistence layer.
> For an HTTP feature the port is the API itself; for anything else it is the
> documented port, process-level where the feature is — "the port is the API"
> never becomes "the port is always HTTP". In
> hexagonal-architecture terms: a driving port whose actor is the acceptance
> suite — the inspector's access hatch, reserved in the contract, never a
> hole cut in the fence. A port that "conveniently" exposes internals defeats
> the point; treat that as a contract defect.

**Two tracks.** Design-bearing stories take the full loop (`track: spec`).
Mechanical changes (chores, config, doc fixes) take the **fast track**
(`track: fast`): direct implementation + review + your merge, with an
**escalation valve** — the moment a fast change grows a real decision, it is
relabelled back onto the spec track.

**Three gates, all yours.** `status: ready-for-spec` (design this),
`status: ready-for-dev` (build this), and the final merge. Commands and agents
never apply gate labels — structurally, the machine can run the pipeline but
cannot authorize it.

## Commands

| Command | What it does |
|---|---|
| `/roz-gate:init` | one-time repo bootstrap (labels, config, personas, templates) |
| `/roz-gate:to-issues` | live intake: the `product` agent (under the intake brief) clarifies your idea one question at a time; the main agent only relays and publishes the confirmed story — one issue = one story |
| `/roz-gate:intake <request> <record>` | forge-free intake: reads the request file, clarifies it in the conversation (the `product` agent under the intake brief, one question per turn), confirms the story with you, then writes the **intake record** — the request verbatim, each `Q<j>` with its answer and provenance (`counterpart` / `recommendation` / `assumed`), the stories with acceptance criteria, what is unresolved, `## Status` `confirmed` (or `incomplete: <why>` on an early exit); no issue, label or commit |
| `/roz-gate:next-stage [n]` | advance one issue — spec stage, implementation + review, validation once the implementation has landed (Path B2), or fast track — routed by its labels and CR state; prints the workflow map first |
| `/roz-gate:spec-answers [n]` | fold your answers on spec-CR threads back into the spec, resolve the threads |
| `/roz-gate:spec <request> <record> <dir> [story]` | forge-free spec: reads the request, a `confirmed` intake record (and the repo) — `story` picks one when the record has several — the seats draft `spec.md` / `technical-spec.md` per `references/spec-brief.md`, each open question is asked in the conversation one per turn and folded into the rules or clauses by the seat that raised it, and `<dir>` gets both documents plus `spec-status.md` (`reviewed` — the round completed — or `draft: <why>`, and the unresolved list); no branch, CR or label, and `reviewed` is no gate approval |
| `/roz-gate:integrate [n]` | run the stage-(6) verdict: merge what is open (never what is merged), run the acceptance suite, classify red (up to `fix_rounds` rounds), finalize green |
| `/roz-gate:review-answers [n]` | host one turn of your stage-(7) review: answer your CR comments from the artifacts, dispatch a seat when judgment is needed, change only what you confirm |
| `/roz-gate:tip <n>` | what does #n need next? reads its labels, CRs, threads and branches and answers in the terminal — your move (with links and the `workflow.md` passage), the loop's move if you do nothing, and what is off when a label pair or a branch is wrong; read-only — no label, no comment, no commit, no lock |
| `/roz-gate:config` | set one of your eight loop keys — the base branch, the inbox label list, the inbox assignee list, the helper model, the branch user, the branch template, the worktree copy list, the patrol pass size — from a menu; on Claude Code 2.1.287 or later the plugin's mod answers it with no model turn, the prompt is the fallback; the write is `bin/roz-config`'s, per clone, never committed |
| `/roz-gate:patrol` | one supervisory pass: a read-only scanner sub-agent classifies every open issue into one table (the main agent's context never holds the forge reads); the main agent invokes whichever command the table authorizes, triages the inbox, reports what waits on you |
| `/roz-gate:uninit` | retire the loop from this repo: verify nothing is in flight, remove the scaffolding `init` installed, keep every work product — run before `/plugin uninstall` |

Run `/roz-gate:patrol` manually as a "what's next" button, or schedule it
(e.g. every 30 minutes) for an unattended loop — it acts on up to `patrol_issues_per_pass` in-loop issues
per pass (default one, in priority order, each issue at most once) — what it
does not reach shows as `queued: <action>` in the report, `queued: integrate`
included: there is no label for (6) — and triages the whole inbox every pass, treats the `processing` label
as a lock, never applies a gate label, and reports one a bot identity applied
(the scanner audits the forge's label events) as an illegal state it never
acts on. A `ready-for-dev` applied again on a stage that passed — its
implementation CR merged — is reported the same way: remove it, and
patrol resumes from the CRs. A gated issue with an open blocker on the forge
(GitHub's `blocked by`, GitLab's `is_blocked_by` link) reads
`waits on #n` and is not started until the blocker closes; a lookup the
forge refuses reads `blockers unknown` and lands in your queue. Patrol only
reads those relationships — it never writes one. The report is one fixed
table, `| issue | state | this pass | needs you |`, one row per issue and
none citing an earlier pass, then `Your queue:` — exactly the rows that
need you, each with its link; anything else goes under `## Details`.

## The inbox: filing ideas from your phone

Open an issue from the forge's mobile app with **no labels** — two rough
sentences are enough (the "Idea" template `init` installs reminds you). An
issue with no `track:` label is the **inbox**: invisible to the rest of the
loop. A busy tracker can narrow it — yours, per clone, set from a menu with
`/roz-gate:config` (`inbox_label` / `inbox_assignee`): only track-less issues
carrying any of those labels / assigned to any of those logins are the inbox
(both set = both); everything else is a plain issue patrol counts in
its report and never comments on. Three beats — **ask once, summarize on demand, the label confirms**:

1. Patrol posts **one** batch of clarifying questions (numbered, each option
   with a marked recommendation), then answers every human comment on its
   next pass — one `**[intake] · reply**` per pass covering everything said
   since, whoever said it (a bot never triggers one); a reply never re-asks
   the batch and decides nothing. Free-form discussion, anyone may weigh in,
   from any device.
2. The **issue assignee** (unassigned → the author) ends a comment with the
   line **`summary`** whenever the discussion feels settled — or
   immediately, if the recommendations look right; corrections and the
   request can share one comment. The agent condenses the body + all
   comments into one summary — must-read on top (story, acceptance
   criteria, suggested track, assumptions, contested points), context and
   the attributed decision trail folded below it; unanswered questions become
   explicit assumptions, disagreements become contested points shown with
   both sides.
3. Looks right? The assignee applies the gate label — `ready-for-spec` (spec
   track) or `ready-for-dev` (fast track). **The label is the confirmation**,
   and it reads: *build the story from everything I said* — only the
   assignee's words drive the issue body; bystander comments never fold in
   without their endorsement. Patrol then rewrites the body and applies the
   track that label choice confirms, and the loop takes over. Off? Reply
   corrections — end with `summary` to re-read first, or label directly:
   finalize folds your corrections either way.

Both intake paths run the same brain: the `product` agent dispatched under
`references/intake-brief.md`. The orchestrator never does clarification
thinking in its own context — it relays, posts, and publishes.

## Labels & state machine

| Label | Kind | Applied by |
|---|---|---|
| `track: spec` / `track: fast` | track | intake, after your confirmation |
| `status: ready-for-spec` / `status: ready-for-dev` | **gate** | **you, only ever you** |
| `status: in-spec-review` | transient | spec stage (also the mid-flight re-entry state for QA ambiguities) |
| `status: in-user-review` | transient | main agent — work that passed the verdict, waiting on your review; the (7) conversation lives here |
| `status: processing` | lock | any running command; coexists with the phase label (a stale pair = crash forensics) |
| `status: blocked` | transient | a stopped command — evidence + recommendation posted as an issue comment titled `**[<command>] · blocked**`, ending with **To resume:** (the label move, where to answer); you decide |
| `type: feat` / `type: fix` / `type: chore` | informational | you, optionally — only the `{type}` of a `branch_template` reads it; never a gate, never touched by a command |

No `track:` label = inbox (pre-loop). No `status:` label = in flight (the open
CRs are the state). Your merge is the close: where the forge does not close
the issue on it (GitLab; any CR targeting a release branch), patrol's next
pass **closes out** — labels off, one `shipped` comment, issue closed. Commands validate invariants and **stop on violations —
they never repair labels**.

The rules that protect you from the agents are not just prose: bundled
**PreToolUse hooks** enforce them at the tool layer, before the tool runs,
fail-closed, with a message pointing back at the protocol. A guard that
cannot finish its check — `python3` missing or unable to start, or the guard
crashing — blocks the call as well, and says it is a tool failure, not a
protocol block (2.18.0). *Prompt discipline is the manners; the hook is the
law.*

| rule | blocks | why | since |
|---|---|---|---|
| **A** | an `**[intake] · summary**` posted without the gate holder's `summary` request (or a gate label) | the summary is a human decision point; answered questions alone never trigger it | 1.5.0 |
| **B** | an agent applying `status: ready-for-spec` / `ready-for-dev` | a gate label is an authorization — only the human moves it | 1.5.0 |
| **C** | a marker-carrying comment that opens with a quote block | patrol classifies by the opening token; a quote-opening agent comment reads as a human answer and the loop replies to itself | 1.14.0 |
| **D** | a `git commit` while `technical-spec.md` still carries an open-questions section | a question outside the threaded surface resolves by silent interpretation; the prose measured 0/5 after it was made explicit | 1.15.0 |
| **E** | inside an implementation-blind dispatch — the fidelity review, or QA's own (`seat=qa`) — any read of `src/` (or of the directories `implementation_dirs` lists in its place) outside `<acceptance_dir>` (a suite under `src/test/…` stays readable, and so does the test port the marker's `read=` lines name — `technical-spec.md`'s `**Test port**` line), or a git action on a `feat/<n>` ref — or on the implementation branch the dispatch marker names, under a `branch_template`; a `src/` that only appears in an echo, a comment or a heredoc body is a mention, not a read | the blindness the integration verdict rests on — a green looks identical either way; since 2.0.0 the QA branch carries the implementation, so the hook is the blindness | 1.16.0 |
| **F** | a question comment (`**[<role>] · Q<k> · <label>**` / `**Q<n> · <label>**`) whose options are not `- (a)` / `- (b)` bullets | the forge renders consecutive lines as one paragraph — options as prose reach the holder's phone run together, and the `3a` shorthand has nothing to point at | 1.35.0 |
| **G** | a STOP comment (`**[<command>] · blocked**`) without its **To resume:** line | the comment is what the holder reads on a phone — without the label move and the channel, they leave `blocked` on and answer where nothing listens | 1.36.0 |
| **H** | a CR-OPEN (`gh pr create` / `glab mr create`) whose diff touches `<specs_dir>/*/technical-spec.md` and whose body has no `## Contract deviations` section | the contract is corrected during implementation; a correction nobody declared reaches QA and the reviewer as a silent edit | 2.0.0 |
| **I** | an `**[intake] · reply**` on an issue where no human comment follows the latest agent `**[intake]` comment, or with no human gate holder, or wearing a gate label | a reply answers a human — with nothing to answer, the loop talks to itself; once the label is on, finalize owns the issue | 2.5.0 |
| **J** | the loop's `git worktree add …/roz-gate/wt/…` sharing its Bash call with anything else (chained, wrapped, backgrounded), or run as `git -C <dir> worktree add` | the `sync-worktree` hook copies your gitignored files (`worktree_copy`) only when the call returns — a chained `&& <test>` would run without `.env` | 2.6.0 |
| **K** | in a loop worktree (`roz-gate/wt/…`), a `git merge` / `git pull` of any branch but `origin/<default_branch>` or a `branch_template` branch of the same issue; a merge after a `cd` the hook cannot resolve (`cd "$WT"`) is denied too, in a repository that has loop worktrees | the base lacking code the issue needs is a STOP (sync the base), never a merge of another branch — ConsoleAPI #1 brought 79 foreign commits into a spec CR that way; your own checkout is never judged | 2.9.0 |
| **acceptance** | editing the acceptance suite on a spec branch (`spec/<n>`, or whatever `branch_template` renders) — the branch of the worktree that holds the edited file, never the session's; a stored `branch_template` that is invalid denies every suite write | a weakened assertion re-runs green and turns the verdict into an echo of the implementation | 1.11.0 |

Details, the fidelity-dispatch marker, and how to add a rule: `hooks/README.md`.

Every state-mutating command has exactly two exits: **Done** (deliverable
produced, lock removed) or **STOP** (remove its worktree, set `blocked` alone,
post evidence + a recommended next step — titled `**[<command>] · blocked**`
and ending with a **To resume:** line: the label to clear, the phase to apply,
where the answer goes; the hook denies the comment without it). No third exit — so any terminal state
is readable from the labels alone. At stage (7) the STOP exit takes the form of
a prefixed `**[review] · question**` rather than `blocked`: `blocked` means "halt
the machine", and at (7) no machine is running — you are; setting it would also
remove `in-user-review` and hide a live conversation from patrol. Same rule, no
label to swap.

## Forge support

Commands are written against about 30 named forge operations (LABEL-ADD,
CR-OPEN-DRAFT, THREADS-LIST, THREAD-RESOLVE, …). Two adapters map them to
concrete CLI:

- `references/forge-github.md` — `gh` (+ GraphQL for review threads)
- `references/forge-gitlab.md` — `glab` (REST discussions API)

Notable GitLab differences, handled by the adapter: MRs instead of PRs; inline
threads need the MR's diff SHAs; and labels use **scoped labels**
(`track::spec`, `status::ready-for-dev`) so the platform itself enforces
"exactly one track, at most one status" — while the `processing` lock stays a
plain label on purpose, because it must *coexist* with the phase label it
locks. Issue templates live at `.github/ISSUE_TEMPLATE/idea.md` vs
`.gitlab/issue_templates/idea.md`.

Adding another forge = writing one more adapter file with the same operation
names; no command changes.

## Agent identity

By default the agent acts as **you** — your `gh`/`glab` session (`user`
mode, zero setup). Opt into **bot mode** and it gets its own face on the
forge: a **GitHub App** (`your-bot[bot]`) or a **GitLab project access
token** bot. Three things change:

- **You can tell who's speaking** — agent comments carry the bot author;
  authority checks compare authors, not text markers.
- **Your phone finally rings** — an agent posting under your own account
  suppresses every notification; a bot's questions and summaries actually
  ping the assignee. Async intake starts working from anywhere.
- **Your credentials stay yours** — the agent holds a short-lived
  installation token or a revocable project token, never your session.

One invariant holds in both modes: **a bot never holds a gate.** Bot-created
issues are born with a human assignee, and gate labels stay human-only —
hook-enforced.

Setup is a one-time human task (the plugin never creates credentials):
follow [`references/identity-github-app.md`](references/identity-github-app.md),
then add these keys to the config block:

```
- agent_identity: bot
- bot_login: your-bot            # app slug / project-bot username
- bot_app_id: 123456             # GitHub only — the App ID
- operator: your-forge-login     # default assignee for bot-created issues
```

Every bot-mode forge call and push goes through `bin/roz-forge`, which mints
the GitHub installation token per call (or reads the GitLab token file) and
sets it in that one `gh` / `glab` / `git push`: the token is in no command
the agent writes, no output it reads and no transcript. That reduces the
credential's exposure on the documented path; it is not isolation (the key
file is readable by your user). Keys absent = user mode, unchanged.

## Per-project configuration

`init` writes a `### Roz Gate config` block into your `CLAUDE.md`; every
command reads it before acting. The block may live in `CLAUDE.local.md`
instead (untracked, per clone — a shared `CLAUDE.md` it must not touch): the
hooks and the commands read `CLAUDE.md` first, then `CLAUDE.local.md`, in the
checkout and in the main worktree:

```
- forge: github | gitlab
- test: <full-suite command>            e.g. uv run pytest / npm test — in a linked worktree
- acceptance_dir: tests/acceptance
- acceptance_test: <one feature's acceptance command>   in a linked worktree
- env_sync: <dependency sync command>   e.g. uv sync / npm ci
- lockfile: <lockfile name>             the only mechanical merge carve-out
- lockfile_regen: <regen command>
- specs_dir: docs/specs
- acceptance_layout: <convention> # optional — suite layout; absent = one folder per feature
- implementation_dirs: lib, app   # optional — where the code lives, for rule E; absent = src/ (the list replaces it)
- trace_marker: <marker syntax>   # optional — scenario-trace marker on tests; absent = qa declares one
- agent_identity: bot            # optional — see "Agent identity"; absent = user
- bot_login: <bot username>      # optional
- bot_app_id: <GitHub App ID>    # optional — bot mode on GitHub
- operator: <your forge login>   # optional
- fix_rounds: 3                   # optional — fix-and-rerun rounds at (6) and in a (7) hand-back; absent = 3, 0 = every red stops
- review_ignore_logins: <login>, <login>   # optional — logins whose review comments are never answered; absent = everyone is answered, bots included
```

`test` and `acceptance_test` run **in a linked worktree** (`git worktree add`,
under `.git/roz-gate/wt/<branch>`), never in your checkout — a tool that
resolves `.git` as a directory (Maven's git-commit-id plugin, some version
plugins) needs its worktree-safe flag (`-Dmaven.gitcommitid.skip=true`), or
the first integration red is a harness issue, not a verdict. Gitignored
files are not in a fresh worktree, so the plugin's `sync-worktree` hook
fills it as `git worktree add` returns: your gitignored files (`worktree_copy`, default `.env`) are copied in
from your checkout, never overwriting, never written back (#122).

Eight keys are **yours, per clone** — never in the block, never committed.
`/roz-gate:config` shows them and sets one from a menu; with arguments it
skips the menu. On Claude Code 2.1.287 or later the plugin's mod
(`hooks/config-menu.tsx`) answers the command itself — a pane to pick the
key and type the value, no model turn; where mods do not load, the prompt
runs as the menu. Either way the write is done by the plugin's
`bin/roz-config`, a stdlib Python tool, never by the model or the mod.

On Claude Code 2.1.289 or later a second mod, the **seat pane**
(`hooks/seat-pane.tsx`), opens a `Roz Gate` side pane when the first sub-agent
starts in a session: each seat running now is an animated 8-bit Roz —
product swims, em puts its shades on, implementer surfs, qa squats,
reviewer walks the beach — with its task and how long it has run; with no
seat running, Roz stands by. Close it and it stays closed for the session.
It recognises a seat by its default agent type; every other agent — patrol's
scanner and commit sub-agents, a seat linked to your own agent — is shown as a plain Roz under its agent type. The sprites are drawn in
the terminal; desktop, VS Code and mobile show a text list. It only
watches: it changes nothing the loop does.

```
/roz-gate:config                                  # menu: pick the key, enter the value
/roz-gate:config default_branch release/20261006  # the loop's base; default = the remote's HEAD
/roz-gate:config inbox_label discuss, idea        # inbox filter: any of these labels, comma-separated (default: none)
/roz-gate:config inbox_assignee <login>           # inbox filter: any of these logins (default: none)
/roz-gate:config helper_model <model id>          # patrol's scanner and every command's commit sub-agent (default: the runtime's; seats are never configured)
/roz-gate:config branch_user <login>              # the {user} slot of branch_template (default: your forge login)
/roz-gate:config branch_template {type}/{user}/{n}/{seq}  # your branch names (default: {kind}/{n}); see "Branch names"
/roz-gate:config worktree_copy .env, config/db.yml  # gitignored files (files only) copied into the loop's worktrees (default: .env; "" = none)
/roz-gate:config patrol_issues_per_pass 2         # in-loop issues one patrol pass acts on, in priority order (default: 1)
/roz-gate:config inbox_label                      # no value = back to the default
```

They live in `.claude/roz-gate.local.json` (added to `.git/info/exclude` on
first write); commands read them through `bin/roz-config --json`. An
upgraded repo that still carries them in the block is migrated once, on the
first run; a line `roz-config` would refuse is reported, never migrated. Teams on sprint
release branches set `default_branch` to the current one and change it at
handover; an issue already cut from the previous base is yours to move —
retarget its CR and rebase — the loop never pins a base per issue. The other
block keys are init-time facts, edited by hand.

### Branch names

The loop cuts four branches per issue — spec, feat, qa, fast — named by one
template, `branch_template`: a local key, yours per clone, set with
`/roz-gate:config branch_template <template>` (since 2.4.0; a block line
from an earlier release moves into the local file once). Unset, it is
`{kind}/{n}`: `spec/<n>`, `feat/<n>`, `qa/<n>`, `fast/<n>`, as every release
before 1.29.0. Your commands and the hooks render the same names from it:

| placeholder | renders as |
|---|---|
| `{kind}` | `spec` / `feat` / `qa` / `fast` |
| `{type}` | `spec` for the spec branch, `test` for the qa branch, the issue's `type:` label (`type: feat` / `fix` / `chore`, created by `init`, applied by you; absent = `feat`) for feat and fast |
| `{user}` | your `branch_user` (`/roz-gate:config`), default your forge login |
| `{n}` | the issue number |
| `{seq}` | the attempt — `1`, then **one past the highest** on the remote when a closed spec CR is re-entered (`1 + max`, not a count — a removed attempt leaves a gap, never a collision); the old branches stay, nothing is deleted |

`{type}/{user}/{n}/{seq}` renders `spec/pwliangc/5/1`, `fix/pwliangc/5/1`,
`test/pwliangc/5/1`. A template needs `{n}` and one of `{kind}` / `{type}`;
`bin/roz-config` refuses anything else, or a placeholder used twice; a
hand-edited invalid one stops the cut and denies every acceptance-suite
write. Because another person's `{user}` and an attempt's `{seq}` cannot be
computed, a command **finds** an existing branch on the remote by pattern
and never guesses its name — the branches your template renders; one cut
under another developer's template is not found. Without
`{seq}` a re-entered spec stage still stops and hands you the delete
command, as before. **`bin/roz-branch`** is this contract as code (2.15.0):
`expand`, `snapshot` (the one `ls-remote`), `match` (pure, over a snapshot),
`lookup`, `validate`; patrol's scanner binds through it, the hooks share its module,
and a remote that cannot be read is *unknown*, never "no branch". Your
forge may delete a head branch when its CR merges ("automatically delete
head branches", "delete source branch"): the snapshot also reads the head
names merged CRs remember, so patrol still finds the merged CR and closes
the issue out. Details: `references/branch-names.md`.

`init` also writes a `### Roz Gate personas` block — **fixed seats, swappable
occupants**. The five role names (product, em, implementer, qa, reviewer) are
the workflow's vocabulary and never change; each seat maps to the subagent
actually dispatched. Already have a `backend.md` you've tuned for months?
Link it — your file stays yours, unmoved and unrenamed:

```
- product: roz-gate:product        ← plugin default
- em: roz-gate:em
- implementer: backend             ← your existing agent, seated
- qa: roz-gate:qa
- reviewer: roz-gate:reviewer
```

Every command reads the block through one tool, `bin/roz-persona --json`: a
seat with no line takes `roz-gate:<seat>`, the implementer `implementer` only
when `.claude/agents/implementer.md` exists. A seat with no usable agent
(`PERSONA_UNMAPPED`, `AGENT_TYPE_UNAVAILABLE`) stops the run — the loop never
picks a stand-in.

**Persona is swappable; the contract never is.** Every dispatch attaches the
seat's Owns/Never contract (qa never reads the implementation, the reviewer
never writes code, …) — and at link time `init` reads your agent against its
seat's contract and flags text that fights it, so a linked persona can't
quietly break the loop's information walls. An unlinked implementer seat gets
the classic treatment: the plugin's charter template instantiated into
`.claude/agents/implementer.md`, its `## Stack` section filled with *your*
stack's anti-patterns.

## Adopting on a less mature project

Don't turn everything on at once. The staged path, each stage stable on its
own: **(1)** independent review only — route every AI diff through the
reviewer; **(2)** add the spec stage + Q&A threads for one real feature;
**(3)** add blind QA + the integration verdict; **(4)** add patrol when enough
work is in flight that manual advancement is the bottleneck. A project with no
tests should start at (1) and build test culture before (3) can mean anything.

## Leaving Roz Gate

Retirement is two steps, **in this order**:

1. In **each** adopted project: `/roz-gate:uninit`. It refuses to run
   mid-flight (open issues with `track:`/`status:` labels, open loop CRs),
   then removes what `init` installed — the CLAUDE.md section, the
   `implementer` persona (asked first), the idea issue template. Forge labels
   are **kept** by default: deleting them would erase them from closed issues'
   history; ask explicitly if you want them gone. Specs and the acceptance
   suite are work products, never touched — from that point they're ordinary
   project assets.
2. Only when every project is clean: `/plugin uninstall roz-gate`. Order
   matters — uninstalling first deletes `/roz-gate:uninit` along with the
   plugin, leaving the cleanup to you by hand.

## Repository layout

| directory | role | who reads it | when it takes effect |
|---|---|---|---|
| `commands/` | the entry points (`/roz-gate:*`) | Claude Code, then the agent | invocation |
| `references/` | protocol docs, seat briefs, forge adapters | the agent, when a command names the file (`next-stage` reads only its routed path's, `references/next-stage-path-*.md`) | runtime |
| `agents/` | the built-in personas (product, em, qa, reviewer) — referenced, never copied | the agent, at dispatch | dispatch |
| `bin/` | the loop's stdlib Python tools — `roz-config`, `roz-branch`, `roz-state`, `roz-check`, `roz-persona`, `roz-forge` (bot mode) | the agent, through a shell call | runtime |
| `skills/` | `eval-fixture` — a maintainer's tool that drafts a sanitized eval fixture from a real issue; **not part of the loop**, never loaded by a command, invoked by the user only (`/roz-gate:eval-fixture <issue>`) | the maintainer, in a source project | when typed |
| `templates/` | target-repo scaffolding, instantiated by `init` and removed by `uninit` | the target repo | install time |
| `hooks/` | deterministic enforcement, the `/roz-gate:config` mod and the seat pane (one entry, `hooks/mods.tsx`), and their tests ([hooks/README.md](hooks/README.md)) | the machine, before a tool runs or a command answers | tool time |
| `evals/` | the eval ledger — lint, replay, judgment ([evals/README.md](evals/README.md)) | developers of the plugin | dev time; lint on pre-push and CI |
| `.githooks/` | this repo's own gates (thin entry points) | git, on commit and push | commit / push |
| `docs/` | human-facing pages (roadmap, site) | humans | never loaded by the agent |
| `tools/` | dev-only tooling for this repo (naming check, dev setup, changelog) — never used at plugin runtime | developers of the plugin | dev time; pre-commit and CI |
| `.claude-plugin/` | the manifest (name, version) | Claude Code | install |

Two axes organize this. **Who reads it**: the agent at runtime
(`commands/`, `references/`, `agents/`), the machine (`hooks/`,
`.githooks/`), humans (`docs/`, `evals/`), or the target repo
(`templates/`, instantiated). **When it takes effect**: install
(`templates/`, the manifest), runtime (everything the agent loads), or dev
time (`evals/`, the gate).

One deliberate asymmetry: four personas live in `agents/` and are
*referenced* by the target repo's config, but the implementer lives in
`templates/` and is *copied* — it is the only seat that must absorb the
target repo's own coding guidelines, so it has to be a file the target repo owns.

File names: Python is `snake_case` (importable), shell is `kebab-case`,
markdown is lowercase-kebab except the ecosystem caps (`README`,
`CHANGELOG`, `ROADMAP`, `CLAUDE.md`, `CONTRIBUTING`), the eval ledger's
index (`evals/LEDGER.md`) and the eval fixtures, which are data
keyed by ledger case id (or, under `evals/replay/variants/`, by variant
letter). Enforced by `.githooks/pre-commit` and re-checked
by a CI step over the whole tree (one predicate: `tools/naming.py` — repo
hygiene, deliberately not a case in the eval ledger).

And the line between `references/` and `docs/`: everything in
`references/` is agent input, so every line there is a token cost on every
run that loads it (lint `L21` records the total and each file's count:
`evals/README.md` § Prose size); `docs/` is for humans and is never
loaded. Do not put human reading material in `references/`.

## How we know it works

Three evidence tiers under `evals/` (the ledger: `evals/README.md`):

- **lint** — static checks on the plugin's own prose and hook code, on every
  push: each case is a defect that actually shipped, or its identical shape,
  proven against positive and negative fixtures.
- **replay** — the real commands run headless in a sandbox repo against a
  stateful forge stub, graded by code from the forge journal, the transcript
  and the pushed refs; the observed pass rate over k runs with a Wilson
  interval — rates, never booleans; an invalid run is never a red.
- **judgment** — LLM-as-judge on real historical issues frozen at the moment
  before the loop ran: "did it surface the thing that changed the human's
  mind", quote-verified, recall and precision reported separately.

The release gate runs lint and the hook unit tests on every push. What has
been measured on a model — each recorded baseline with its SUT, plugin
version, date, k and interval, and the cases never measured — is in
[`evals/README.md` § Recorded baselines](evals/README.md#recorded-baselines),
rendered from data; this page carries no figure that can go stale. Every case
derives from one repository and one operator — green proves no regression on
work shaped like that, nothing about shapes never run.

New fixtures start as drafts: `/roz-gate:eval-fixture <issue>`
(`skills/eval-fixture/`) turns one real issue of the project it runs in into
a sanitized, portable draft for human review. It is a maintainer's authoring
tool, not a stage of the loop (`evals/CONTRIBUTING.md` § 11).

## Design principles (the short version)

1. One accountable orchestrator; specialists never share a session.
2. Roles are defined by what they must **not** do — that's what buys
   independent derivations.
3. Contracts, not conversations: exchanges between agents are written and on
   the record, or don't happen at all (QA).
4. QA starts after the implementation lands and tests the contract as built —
   blind by hook, never editing an assertion to what it observed; the
   verdict at integration is the only honest "does it match the spec".
5. Ambiguity stops the line — agents surface questions, never guess.
6. Humans hold the gates; the machine cannot authorize itself.
7. State lives in labels and CRs, never in a session — crash-safe, auditable,
   schedulable.
8. A rule either has teeth or is measured; prose alone is a hope.

## Troubleshooting

- **Not sure what an issue needs?** `/roz-gate:tip <n>` reads its labels, CRs,
  threads and branches and answers from the workflow: your move, the loop's,
  and the repair when a label pair or a branch is off. It writes nothing.
- **Your checkout is never touched.** Commands do every checkout, merge, commit
  and test run in a linked worktree under `.git/roz-gate/wt/<branch>` and remove
  it on exit — so a scheduled patrol can fire while you are mid-edit on the
  default branch. A worktree left behind by a killed run: `git worktree list`,
  then `git worktree remove --force <path>`. The commit in that worktree is
  made by a **commit sub-agent** (`references/commit-brief.md`): your
  pre-commit hooks' output lands in its context, not the main agent's, and
  the main agent pushes from the SHA it returns.
- **Stale `processing` + a phase label** — a run was killed mid-flight. Look at
  what the dead run left (the phase label says where), clear the lock, re-run;
  commands are idempotent on re-entry.
  `processing` **alone**, beside no phase label, is a QA resume killed in
  flight (it holds the lock to its outcome): clear it and the next patrol
  pass's `resume-qa` finishes the resume.
- **`status: blocked`** — read the issue comment: evidence + recommendation,
  and its last must-read line, **To resume:** — which label to apply and
  where to answer. Decide, do that; the step re-runs from clean state.
- **Illegal label state reported** — a command found an invariant violation and
  stopped on purpose. Fix the labels by hand (you have the evidence); commands
  never repair labels themselves.
- **QA CR never leaves draft** — QA is paused on an open question; check the
  spec CR for an unresolved thread, or the issue for `in-spec-review`. Every
  thread resolved and no label: a QA resume died before its outcome — the
  next patrol pass's `resume-qa` finishes it (a `**[<command>] · resuming
  qa**` comment on the issue says one is owed).

## License / provenance

Released under the MIT License — see [`LICENSE`](LICENSE).

Extracted from a working single-repo implementation of the methodology
described in *AI-Native Software Development: The Roz Gate* — role charters,
label state machine, STOP protocol, and the integration-verdict design are
ports of that system, generalized and made forge-neutral.
