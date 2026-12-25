# Forge adapter — GitLab (`glab`)

Concrete CLI for every forge operation the roz-gate commands name. All `glab`
calls infer the project from the current directory's git remote. Vocabulary: a
**change request (CR)** is a GitLab **Merge Request**. Works with gitlab.com and
self-hosted instances (`glab auth login --hostname <host>` first).

Prerequisite: `glab auth status` succeeds for the remote's host.

## Identity

Two modes, set by `agent_identity` in the Roz Gate config (key absent →
`user`):

- **`user`** (default): every op runs as the human's `glab auth login`
  session — the pre-1.7.0 behavior, unchanged.
- **`bot`**: every CAPITALIZED-OP runs as the project's **project access
  token** bot (`bot_login` = its full username,
  `project_<id>_bot_<hash>`; one-time setup in
  `references/identity-github-app.md`, GitLab section):
  - Prefix every CAPITALIZED-OP with `python3 ${CLAUDE_PLUGIN_ROOT}/bin/roz-forge`
    (`… roz-forge glab issue note …`, `glab api` alike): it reads the token
    file and sets it in that one `glab`'s environment. Never read, print or
    export the token yourself. Exit 2 (`no forge call made`) is a STOP,
    never a retry as bare `glab`.
  - `glab api` POST/PUT bodies with array or nested params (e.g.
    `scopes`, `position`) must be sent as JSON —
    `--input -` plus `-H 'Content-Type: application/json'`; form
    encoding of arrays fails.
  - ISSUE-CREATE always sets `assignee_ids` to the config's `operator` —
    a bot-authored issue must never be born holder-less; a bot is never
    a gate holder.
  - Git: push with `python3 ${CLAUDE_PLUGIN_ROOT}/bin/roz-forge git push [-u] origin <branch>`
    (no other shape) — and commit with per-command
    `git -c user.name/-c user.email` author flags, never writing
    identity into the repo's git config.

## Labels: the scoped-label scheme

GitLab **scoped labels** (`key::value`) let the platform enforce "at most one
label per scope" natively — roz-gate uses this deliberately:

- `track::spec` / `track::fast` — scoped: **exactly-one-track is enforced by the platform.**
- `status::ready-for-spec`, `status::ready-for-dev`, `status::in-spec-review`,
  `status::in-user-review`, `status::blocked` — scoped: at-most-one-status enforced.
- `processing` — a **plain, unscoped label**, deliberately outside the `status::`
  scope. The lock must **coexist** with the phase label it locks (a stale
  `processing` + phase pair is the crash-forensics record); a scoped
  `status::processing` would silently replace the phase label and destroy that
  evidence. Never scope the lock.

Wherever a command names a label like `status: ready-for-spec`, read it as
`status::ready-for-spec` on GitLab; `status: processing` is the plain label
`processing`.

## Issues & labels

| Op | Command |
|---|---|
| ISSUE-LIST | `glab issue list --output json` (add `--label "<label>"` to filter; the JSON carries `assignees`, which the inbox filter reads) |
| ISSUE-VIEW | `glab issue view <n> --output json` (comments: `glab api "projects/:id/issues/<n>/notes"`) |
| ISSUE-COMMENTS-LIST | `glab api --paginate "projects/:id/issues/<n>/notes?per_page=100" --jq '[.[] \| select(.system == false) \| {id, body, author: .author.username, created_at}]'` (async intake's human-comment test — `references/patrol-scan.md`. System notes — label, assignee and state changes — are not comments; a project access token bot's username is `project_<id>_bot_<hash>`, a group token's `group_<id>_bot_<hash>`) |
| LABEL-ADD | `glab issue update <n> --label "<label>"` |
| LABEL-REMOVE | `glab issue update <n> --unlabel "<label>"` |
| ISSUE-COMMENT | `glab issue note <n> --message "..."` |
| CR-COMMENT | `glab mr note <iid> --message "..."` (a top-level MR note — the reply to a CR-COMMENTS-LIST item) |
| COMMENT-EDIT | `glab api -X PUT "projects/:id/merge_requests/<iid>/notes/<note-id>" -f body="..."` (issues: same shape under `issues/<n>/notes/<note-id>`) |
| ISSUE-CREATE | `glab issue create --title "..." --description "..." [--label "<label>"]` |
| ISSUE-EDIT-BODY | `glab issue update <n> --description "..."` (async intake only, at finalize — after the gate holder's gate label) |
| ISSUE-LIST-CLOSED | `glab issue list --closed --label "<track label>" --output json` (patrol's close-out scan only) |
| ISSUE-CLOSE | `glab issue close <n>` (patrol's close-out only — after the MR is merged; GitLab does not close the issue or strip its scoped labels on merge unless `Closes #<n>` sat in the description and the MR targeted the default branch) |
| ISSUE-LABEL-EVENTS | `glab api --paginate "projects/:id/issues/<n>/resource_label_events?per_page=100" --jq '.[] \| {action, label: .label.name, actor: .user.username, created_at}'` (patrol's gate-label audit only — `references/patrol-scan.md`: one line per event; the scanner keeps the `add` lines whose `label` is the gate label worn, and the latest of them is who applied it — `--paginate`, as the GitHub op: a page is 100 events and the gate label's `add` may sit past it. A project access token bot's username is `project_<id>_bot_<hash>`, a group token's `group_<id>_bot_<hash>`) |
| ISSUE-BLOCKERS | `glab api "projects/:id/issues/<n>/links" --jq '.[] \| select(.link_type == "is_blocked_by") \| {number: .iid, state, repo: .references.full}'` (patrol's blocker read on a gated row only — `references/patrol-scan.md`: one line per linked issue that blocks `<n>`, its `state` `opened` or `closed`. On GitLab Free every link is `relates_to`, so the read succeeds with no blockers — that is not a failure. A non-zero exit is a **failed read**, never "no blockers". Read-only: the loop never writes a link (#205)) |
| WHOAMI | `glab api user --jq .username` — the username of the account running the command, the `{user}` slot of `branch_template` when `branch_user` is unset (`references/branch-names.md`); in bot mode the slot is the first `bot_login`, never a forge call |

## Change requests

| Op | Command |
|---|---|
| CR-OPEN | `glab mr create --source-branch <branch> --target-branch <target> --title "..." --description "..."` |
| CR-OPEN-DRAFT | same + `--draft` |
| CR-READY | `glab mr update <mr> --ready` |
| CR-FIND | `glab mr list --source-branch <branch> --output json` (add `--all` when a command must also see merged MRs — the JSON's `state` is `merged` for them, `web_url` is what the close-out comment cites) |
| CR-VIEW | `glab mr view <mr> --output json` (`draft` field) |
| CR-MERGE | `glab mr merge <mr>` (the human's act at (7) — commands never run this) |
| BRANCH-COMPARE | `glab api "projects/:id/repository/compare?from=<base-sha>&to=<head-sha>" --jq '.commits \| length'` — the number of commits `<head-sha>` has that `<base-sha>` lacks (the default `straight=false` compares from the merge-base; patrol's `resume-qa` signal only, `references/patrol-scan.md`: base = `<qa-branch>`'s head, head = `<spec-branch>`'s, both SHAs from the resolver's JSON). A non-zero exit is a **failed read**, not a count of `0` (#495) |

## Review threads (GitLab: "discussions")

All REST, via `glab api`. `:id` is auto-resolved by glab to the current project.
`<iid>` is the MR's internal id.

**THREADS-LIST** — every discussion with resolution state and notes:

```
glab api "projects/:id/merge_requests/<iid>/discussions?per_page=100"
```

Each discussion has `id`, `notes[]` (with `id`, `body`, `author.username`,
`resolvable`, `resolved`, and on an inline note `position.new_path` /
`position.new_line` — the location that routes a human-opened amendment to
its document). A thread is "unresolved" if any resolvable note has
`resolved: false`.

**THREAD-POST-INLINE** — open a discussion anchored to a file line. GitLab
needs a `position` object with the MR's diff SHAs — fetch them once:

```
glab api "projects/:id/merge_requests/<iid>" --jq .diff_refs
# → { base_sha, head_sha, start_sha }
glab api -X POST "projects/:id/merge_requests/<iid>/discussions" \
  -f body="..." \
  -f "position[position_type]=text" \
  -f "position[base_sha]=<base_sha>" -f "position[head_sha]=<head_sha>" \
  -f "position[start_sha]=<start_sha>" \
  -f "position[new_path]=<file>" -F "position[new_line]=<line>"
```

**THREAD-REPLY** — add a note to an existing discussion:

```
glab api -X POST "projects/:id/merge_requests/<iid>/discussions/<discussion_id>/notes" \
  -f body="..."
```

**THREAD-RESOLVE** — resolve the whole discussion:

```
glab api -X PUT "projects/:id/merge_requests/<iid>/discussions/<discussion_id>" \
  -F resolved=true
```

## The other comment channel

A human reviews in more than one place. **Read every channel you write into** —
an unread channel is one intact copy of "the user's comments went unheard".

**CR-COMMENTS-LIST** — top-level MR comments. On GitLab these are notes with no
`position`, i.e. discussions that are not anchored to a diff line:

```
glab api "projects/:id/merge_requests/<iid>/notes?per_page=100" \
  --jq '[.[] | select(.system == false and .position == null)
         | {id, body, author: .author.username, created_at}]'
```

**REVIEWS-LIST has no GitLab equivalent** — GitLab has no review-summary object
(an approval carries no body), so the two channels collapse into one here.
Everything a human writes is a note; the `position == null` filter above is what
separates top-level comments from inline ones.

## Bootstrap (used by /roz-gate:init)

| Op | Command |
|---|---|
| LABEL-LIST | `glab label list --output json` (names under `.[].name`) |
| LABEL-CREATE | `glab label create --name "<label>" --color "<hex>" --description "..."` |
| LABEL-DELETE | `glab label delete "<label>"` (erases it from closed issues too — `/roz-gate:uninit` only, on explicit request) |
| ISSUE-TEMPLATE-PATH | `.gitlab/issue_templates/idea.md` |

Create the scoped names exactly as written (`track::spec` etc.) plus the plain
`processing`. Suggested colors as in the GitHub adapter.

## Known differences that matter to the loop

- **Draft flag** lives in the MR's `draft` field (CR-VIEW), not `isDraft`.
- **Inline anchoring** needs the three diff SHAs; if a spec-doc line moved after
  a rebase, re-fetch `diff_refs` before posting. After any push, `diff_refs`
  refreshes **asynchronously** — re-fetch until `head_sha` equals the pushed
  commit, or the position post 500s.
- Thread resolution is per-discussion (one call), not per-GraphQL-node — simpler
  than GitHub here.
