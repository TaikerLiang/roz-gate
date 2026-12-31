---
description: One-time bootstrap of the Roz Gate in the current repo — detect the forge, create labels, write the workflow + config into CLAUDE.md, instantiate the implementer persona, add the idea issue template
---

Bootstrap the Roz Gate in the current repository. Idempotent: every step
checks what already exists and completes only the remainder. Interactive: this
command is always run by the user, in conversation — confirm each inference
before writing it.

## 1. Detect the forge
- `git remote get-url origin` → `github.com` → **github**; a GitLab host
  (gitlab.com or self-hosted) → **gitlab**. Confirm with the user; on gitlab,
  verify `glab auth status` for that host (on github, `gh auth status`).
- Load `${CLAUDE_PLUGIN_ROOT}/references/forge-<forge>.md` — it defines the
  label scheme and LABEL-CREATE / ISSUE-TEMPLATE-PATH used below.

## 2. Detect the stack, confirm the config
Infer from the repo (lockfiles, manifests, CI config) and confirm with the
user, one compact block, not twenty questions:
- (not in the block) `default_branch` — the loop's base, `<spec-branch>` and
  `<fast-branch>` are cut from it and their CRs target it — is per person, per
  clone: the remote's HEAD branch unless set with `/roz-gate:config
  default_branch <branch>` (`.claude/roz-gate.local.json`, never committed).
  Say so in the report; write nothing.
- (not in the block) `branch_template` — your branch-naming convention,
  one template over `{kind}`, `{type}`, `{user}`, `{n}`, `{seq}`
  (`${CLAUDE_PLUGIN_ROOT}/references/branch-names.md`; e.g.
  `{type}/{user}/{n}/{seq}` → `spec/pwliangc/5/1`, `fix/pwliangc/5/1`,
  `test/pwliangc/5/1`) — is per person, per clone: `{kind}/{n}` unless set
  with `/roz-gate:config branch_template <template>`, and its `{user}` slot
  with `/roz-gate:config branch_user <login>` (default = the forge login).
  Say so in the report; write nothing.
- `test` — command that runs the full suite (e.g. `uv run pytest`, `npm test`)
- `acceptance_dir` (default `tests/acceptance`) and `acceptance_test` — command
  for one feature's acceptance dir
- Say it as you ask for the two commands: they run **in a linked worktree**
  (`git worktree add`, under `.git/roz-gate/wt/<branch>`), never in the
  checkout — a tool that resolves `.git` as a directory (Maven's
  git-commit-id plugin, some version plugins) needs its worktree-safe flag
  (`-Dmaven.gitcommitid.skip=true`), or the first integration red is a
  harness issue, not a verdict. Say too that your gitignored files (`worktree_copy`, default `.env`) are copied in by the plugin's
  `sync-worktree` hook — a `test` that loads `.env` finds it there; other
  files go in with `/roz-gate:config worktree_copy` (#122).
- `env_sync` — dependency install/sync command (e.g. `uv sync`, `npm ci`)
- `lockfile` + `lockfile_regen` (e.g. `uv.lock` / `uv lock`;
  `package-lock.json` / `npm install --package-lock-only`)
- `specs_dir` (default `docs/specs`)
- `acceptance_layout` — optional: how the acceptance suite is organized
  (e.g. `one folder per feature` — the default — or
  `one folder per issue, shared fixtures in support/`). Write it only when
  the project deviates from the default.
- `trace_marker` — optional: the machine-readable marker QA puts on
  acceptance tests to bind them to spec scenarios (e.g. a
  `@Traces(issue, scenario)` annotation, a `# traces:` comment). Absent →
  qa picks one idiomatic to the language and declares it in
  `test-spec.md`.
- `fix_rounds` — optional: the fix-and-rerun budget on a red suite at (6)
  and in a (7) hand-back, a non-negative integer (`0` → every red stops at
  once). Absent → 3. Write it only when the project wants another number;
  any other value stops the reading command as a config error.
- `review_ignore_logins` — optional: comma-separated forge logins whose
  review comments the loop leaves unanswered on every CR it reads — the
  spec CR at (2a), the implementation and QA CRs, the fast CR, and at (7) — a review bot the team wants no replies to, or the agent's
  own bot identity (`bot_login` is not on it unless written here). Absent
  → every comment is answered, a bot's included. Write it only when the
  user names a login.
- After confirming: `mkdir -p` the configured `acceptance_dir` and
  `specs_dir` — a configured path must exist from day one, not first
  materialize at stage (6).
- Contract style: does this project expose an HTTP API (contract = API doc) or
  not (contract must include a test port, declared on `technical-spec.md`'s
  `**Test port** — <path>` line)? — recorded as a note in the
  implementer persona, not in the config block.
- **Agent identity** — one question: does the agent act as the human
  (`user`, default) or as its own bot identity (`bot` — GitHub App /
  GitLab project access token)? `user` → write nothing (absent keys mean
  user mode). `bot` → point the user at
  `${CLAUDE_PLUGIN_ROOT}/references/identity-github-app.md` for the
  one-time setup (credential creation is theirs, never automated here),
  then add to the config block:
  - `agent_identity: bot`
  - `bot_login: <app slug / project-bot username>` (comma-separated if
    several)
  - `bot_app_id: <App ID>` (GitHub)
  - `operator: <the human's forge username>` — the default assignee for
    bot-created issues, nothing more; reassigning an issue moves the gate
    as usual.

## 3. Create the labels
LABEL-CREATE per the adapter's scheme:
- github: `track: spec`, `track: fast`, `status: ready-for-spec`,
  `status: ready-for-dev`, `status: in-spec-review`, `status: in-user-review`,
  `status: processing`, `status: blocked`; and the three **type** labels
  `type: feat`, `type: fix`, `type: chore` (colour `#bfd4f2`, description
  "optional, applied by you — the `{type}` of the implementation branch").
- gitlab: scoped `track::spec`, `track::fast`, `status::ready-for-spec`,
  `status::ready-for-dev`, `status::in-spec-review`, `status::in-user-review`,
  `status::blocked` + the **plain** `processing` (the lock must coexist with a
  phase label — never scope it); and scoped `type::feat`, `type::fix`,
  `type::chore`.
Skip labels that already exist. A `type:` label is informational, never a
gate: the human applies it (or not — absent means `feat`); no command ever
applies, removes or validates one, and `branch_template` reads it only
through `{type}`.

## 4. Write the workflow pointer into CLAUDE.md
The section is a **pointer + config block only** — the workflow prose lives in
the plugin (`references/workflow.md`) and is never copied into the project, so
upgrades propagate without touching CLAUDE.md. The template's
`workflow-template vN` stamp is copied verbatim — it versions the template
itself, not the plugin, so routine plugin upgrades never demand a re-init.
- If the project's CLAUDE.md has no `## Development Workflow (Roz Gate)`
  section: append `${CLAUDE_PLUGIN_ROOT}/templates/claude-workflow.md`,
  substituting the config values from step 2 into its
  `### Roz Gate config` block. Create CLAUDE.md if the project has none.
- If the section exists — including a fat pre-0.6 copy of the whole workflow,
  or a legacy section titled `## Development Workflow (Gated Loop)` with a
  `### Gated Loop config` block (the plugin's pre-1.0 name) — **replace the
  entire section with the current template**, carrying over the existing
  config values, reconciled with step 2's answers (show the diff first).

## 5. Seat the team (personas)
The five seats are fixed; who sits in each is written into the
`### Roz Gate personas` block (step 4's template).
- Scan the project's `.claude/agents/` and the user's `~/.claude/agents/` for
  existing agents. For any whose description plausibly covers a seat, propose
  linking it — show each proposed match and why, one compact confirmation,
  not five questions.
- **Linked seat** → write the agent's dispatch name as the seat's value
  (e.g. `implementer: backend`). Never copy, move, or rename the user's file.
  Then **contract-check it**: read the linked file against the seat's R&R row
  (Owns / Never) in `${CLAUDE_PLUGIN_ROOT}/references/workflow.md`. Text that
  fights the Never column — a qa persona that reads implementation code, a
  reviewer that edits code — → show the violating lines; the user amends
  their file or falls back to the default. Never link a failing persona
  silently.
- **Unlinked seat** → the plugin default `roz-gate:<role>`. For an unlinked
  **implementer**: copy `${CLAUDE_PLUGIN_ROOT}/templates/implementer.md` to
  `.claude/agents/implementer.md` (if absent) and fill its `## Stack` section
  with the project's language/framework/store and their known anti-patterns —
  draft from the codebase, show the user, iterate once; seat value
  `implementer`.
- Then run `python3 ${CLAUDE_PLUGIN_ROOT}/bin/roz-persona --json`, show its output,
  and fix a failure (exit 2) here.

## 6. Idea issue template
Write the async-intake capture template to the adapter's ISSUE-TEMPLATE-PATH
(`.github/ISSUE_TEMPLATE/idea.md` or `.gitlab/issue_templates/idea.md`) from
`${CLAUDE_PLUGIN_ROOT}/templates/idea.md`, if not present.

## 7. Report + first steps
Summarize what was created vs. already present. Then print the getting-started
map:
1. File a story: `/roz-gate:to-issues` in conversation, or from your phone —
   an issue with no `track:` label lands in the inbox and patrol will triage it
   in comments ((1b)).
2. You apply the gate label (`status: ready-for-spec` / `ready-for-dev`).
3. Run `/roz-gate:patrol` (manually, on a loop, or scheduled) — it advances
   whatever the labels authorize and reports what waits on you.
4. Your own loop keys — the base branch, the inbox filter, your branch
   names — are set from a menu with `/roz-gate:config` (`.claude/roz-gate.local.json`,
   never committed; the write is `bin/roz-config`'s). Everything else in
   the block is edited by hand.

Nothing in this command applies a gate label, and it never edits an existing
CLAUDE.md section without showing the change first.
