# Forge adapter — GitHub (`gh`)

Concrete CLI for every forge operation the roz-gate commands name. All `gh`
calls infer the repository from the current directory's git remote — never pass
`--repo`. Vocabulary: a **change request (CR)** is a GitHub **Pull Request**.

Prerequisite: `gh auth status` succeeds for the remote's host.

## Identity

Two modes, set by `agent_identity` in the Roz Gate config (key absent →
`user`):

- **`user`** (default): every op runs as the human's `gh auth login`
  session — the pre-1.7.0 behavior, unchanged.
- **`bot`**: every CAPITALIZED-OP runs as the project's GitHub App
  (`bot_login` = the app slug; one-time setup in
  `references/identity-github-app.md`):
  - Prefix every CAPITALIZED-OP with `python3 ${CLAUDE_PLUGIN_ROOT}/bin/roz-forge`
    (`… roz-forge gh issue comment …`): it mints the installation token per
    call and sets it in that one `gh`'s environment. Never mint, print or
    export a token yourself — a bare `gh` outside a CAPITALIZED-OP keeps
    the human's identity. Exit 2 (`no forge call made`) is a STOP, never a
    retry as bare `gh`.
  - ISSUE-CREATE always adds `--assignee <operator>` (the config's
    `operator`) — a bot-authored issue must never be born holder-less; a
    bot is never a gate holder.
  - Git: push with `python3 ${CLAUDE_PLUGIN_ROOT}/bin/roz-forge git push [-u] origin <branch>`
    (no other shape) — and commit with per-command author flags,
    `git -c user.name="<slug>[bot]" -c user.email="<app-id>+<slug>[bot]@users.noreply.github.com" commit …`,
    never writing identity into the repo's git config (the human's own
    commits in the same clone stay theirs).
  - Author shapes differ by API path (`app/<slug>`, `<slug>[bot]`, bare
    `<slug>`) — when comparing, strip the `app/` prefix and `[bot]`
    suffix first. The issue timeline's `actor` for an App is `<slug>[bot]`
    with `type` `Bot` — what ISSUE-LABEL-EVENTS reads.

## Issues & labels

| Op | Command |
|---|---|
| ISSUE-LIST | `gh issue list --state open --json number,title,labels,assignees,author,createdAt` (add `--label "<label>"` to filter; `assignees` and `author` are what the inbox filter and the gate-holder fallback read; `assignees` is what the inbox filter reads) |
| ISSUE-VIEW | `gh issue view <n> --json title,body,labels,assignees,author,comments` |
| ISSUE-COMMENTS-LIST | `gh api --paginate "repos/<owner>/<repo>/issues/<n>/comments" --jq '.[] \| {id, body, author: .user.login, type: .user.type, created_at}'` (async intake's human-comment test — `references/patrol-scan.md`: one line per comment, oldest first. ISSUE-VIEW's comments carry neither the type nor the `[bot]` suffix — `gh` prints a GitHub App as its bare slug; here it is `<slug>[bot]` with `type` `Bot`, a human `User`) |
| LABEL-ADD | `gh issue edit <n> --add-label "<label>"` |
| LABEL-REMOVE | `gh issue edit <n> --remove-label "<label>"` |
| ISSUE-COMMENT | `gh issue comment <n> --body "..."` |
| CR-COMMENT | `gh pr comment <pr> --body "..."` (a top-level CR comment — the reply to a CR-COMMENTS-LIST item; `review-answers`, `spec-answers`; never `--edit-last`, which overwrites the operator's own last comment) |
| COMMENT-EDIT | `gh api -X PATCH repos/<owner>/<repo>/issues/comments/<comment-id> -f body="..."` (top-level issue/CR comments; id from the comment's URL or listing) |
| ISSUE-CREATE | `gh issue create --title "..." --body "..." [--label "<label>"]` |
| ISSUE-EDIT-BODY | `gh issue edit <n> --body "..."` (async intake only, at finalize — after the gate holder's gate label) |
| ISSUE-LIST-CLOSED | `gh issue list --state closed --label "<track label>" --json number,title,labels` (patrol's close-out scan only: an issue the forge closed on merge still wears its loop labels) |
| ISSUE-CLOSE | `gh issue close <n>` (patrol's close-out only — after the CR is merged; GitHub closes on `Closes #<n>` itself only when the CR targets the repository's default branch) |
| ISSUE-LABEL-EVENTS | `gh api --paginate "repos/<owner>/<repo>/issues/<n>/timeline" --jq '.[] \| {event, label: .label.name, actor: .actor.login, type: .actor.type, created_at}'` (patrol's gate-label audit only — `references/patrol-scan.md`: one line per event; the scanner keeps the `labeled` lines whose `label` is the gate label worn, and the latest of them is who applied it. A GitHub App's actor is `<slug>[bot]` with `type` `Bot`; a human's is `User`) |
| ISSUE-BLOCKERS | `gh api --paginate "repos/<owner>/<repo>/issues/<n>/dependencies/blocked_by" --jq '.[] \| {number, state, url: .html_url}'` (patrol's blocker read on a gated row only — `references/patrol-scan.md`: one line per issue the forge records as a blocker of `<n>`, its `state` `open` or `closed`; a blocker in another repository is told apart by its `url` (the response carries `html_url` / `repository_url`, no repository name) — `--paginate`: a page is 30 and an open blocker may sit past it. A non-zero exit — an older GitHub Enterprise Server without the endpoint, a token without the scope — is a **failed read**, never "no blockers". Read-only: the loop never writes a relationship (#205)) |
| WHOAMI | `gh api user --jq .login` — the login of the account running the command, the `{user}` slot of `branch_template` when `branch_user` is unset (`references/branch-names.md`); in bot mode the slot is the first `bot_login`, never a forge call |

Label names use the **space form**: `track: spec`, `track: fast`,
`status: ready-for-spec`, `status: ready-for-dev`, `status: in-spec-review`,
`status: in-user-review`, `status: processing`, `status: blocked`.

## Change requests

| Op | Command |
|---|---|
| CR-OPEN | `gh pr create --base <target> --head <branch> --title "..." --body "..."` |
| CR-OPEN-DRAFT | same + `--draft` |
| CR-READY | `gh pr ready <pr>` |
| CR-FIND | `gh pr list --head <branch> --state open --json number,title,isDraft,baseRefName,state,url` (`--state all` when a command must also see merged CRs — `state` is `MERGED` for them, `url` is what the close-out comment cites) |
| CR-VIEW | `gh pr view <pr> --json number,title,isDraft,state,headRefName` |
| CR-MERGE | `gh pr merge <pr>` (the human's act at (7) — commands never run this) |
| BRANCH-COMPARE | `gh api "repos/<owner>/<repo>/compare/<base-sha>...<head-sha>" --jq .ahead_by` — the number of commits `<head-sha>` has that `<base-sha>` lacks (patrol's `resume-qa` signal only, `references/patrol-scan.md`: base = `<qa-branch>`'s head, head = `<spec-branch>`'s, both SHAs from the resolver's JSON: a SHA needs no branch-name escaping). A non-zero exit is a **failed read**, not a count of `0` (#495) |

## Review threads

Inline threads ride the REST comments API; thread state rides GraphQL.

**THREADS-LIST** — all threads with resolution state, location (`path`, `line` — what routes a human-opened amendment to its document) and comments:

```
gh api graphql -f query='
query($owner:String!,$repo:String!,$pr:Int!){
  repository(owner:$owner,name:$repo){ pullRequest(number:$pr){
    reviewThreads(first:100){ nodes{
      id isResolved path line
      comments(first:50){ nodes{ databaseId body author{login} createdAt } }
    } }
  } }
}' -F owner=<owner> -F repo=<repo> -F pr=<pr>
```

(Resolve `<owner>`/`<repo>` once per run: `gh repo view --json owner,name`.)

**THREAD-POST-INLINE** — open a thread anchored to a file line (one call per
question/finding; `SHA` = head commit of the CR's branch):

```
gh api -X POST "repos/<owner>/<repo>/pulls/<pr>/comments" \
  -f body="..." -f commit_id="$SHA" -f path="<file>" -F line=<line> -f side=RIGHT
```

**THREAD-REPLY** — reply within an existing thread (use the `databaseId` of the
thread's first comment):

```
gh api -X POST "repos/<owner>/<repo>/pulls/<pr>/comments/<databaseId>/replies" \
  -f body="..."
```

**THREAD-RESOLVE** — mark resolved (use the thread's GraphQL node `id`):

```
gh api graphql -f query='mutation($t:ID!){
  resolveReviewThread(input:{threadId:$t}){ thread{ isResolved } } }' -F t=<thread-id>
```

## The other two comment channels

A human reviews in three places, and inline threads are only one of them.
**Read every channel you write into** — an unread channel is one intact copy
of "the user's comments went unheard".

**REVIEWS-LIST** — review summary bodies. A `CHANGES_REQUESTED` review whose
whole content is its body carries no inline comment and appears in neither
THREADS-LIST nor the comments endpoint:

```
gh api repos/<owner>/<repo>/pulls/<pr>/reviews \
  --jq '.[] | {id, state, body, author: .user.login, submitted_at}'
```

States: `COMMENTED` / `CHANGES_REQUESTED` / `APPROVED` (a non-empty body counts
on all three; `PENDING` is invisible to the API by design — an unsubmitted
draft is not yet addressed to anyone).

**CR-COMMENTS-LIST** — top-level CR comments. They live on the *issues*
endpoint, not the pulls one, and they are the default affordance on the PR page
— the reply a human types on a phone lands here:

```
gh api repos/<owner>/<repo>/issues/<pr>/comments \
  --jq '.[] | {id, body, author: .user.login, created_at, html_url}'
```

## Bootstrap (used by /roz-gate:init)

| Op | Command |
|---|---|
| LABEL-LIST | `gh label list --json name --jq '.[].name'` |
| LABEL-CREATE | `gh label create "<label>" --color <hex> --description "..."` (idempotent-ish: add `--force` to update) |
| LABEL-DELETE | `gh label delete "<label>" --yes` (erases it from closed issues too — `/roz-gate:uninit` only, on explicit request) |
| ISSUE-TEMPLATE-PATH | `.github/ISSUE_TEMPLATE/idea.md` |

Suggested colors: `track: *` `#1d76db`; gates `#0e8a16`; transient `#fbca04`;
`status: blocked` `#d93f0b`; `status: processing` `#c5def5`.
