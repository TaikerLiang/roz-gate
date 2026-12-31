#!/usr/bin/env python3
"""The harness's own red-proof: the forge stub's routes and the runners'
resume rule score correctly. No model, no tokens — the stub runs against a
throwaway state, the resume rule against staged result.json files.

    python3 evals/replay/redproof.py

- ROUTES — each argv the stub must route, or refuse, with the journal
  route it must write. `issue close` (patrol's close-out, #41) is a write
  that journals `issue-close`; an absent id stays UNKNOWN. Identity by name
  (`/apps/<slug>`, `/users/<login>`,
  judgment k=2 on 1.17.0) is keyed on the fixture's agent_login: the bot's
  own slug/login is a canned view; a login the fixture names as an author
  is a `User` (or `Bot`) view (#259); any other name is an absent id and
  stays UNKNOWN, a POST to the same target stays UNKNOWN.
- RESUME — a result.json whose invalid_reason is the quota banner is not
  "done": the sweep stopped there and resumes there. Every other result,
  valid or invalid, is.
- EXPORT — the Langfuse exporter's mapping (#80) on a staged run dir: one
  trace per run with the case's session and verdict tag, a generation per
  API call (events sharing a message id merged, tool results interleaved)
  carrying its usage, a tool span ended by its matched
  tool_result, the sub-agent event nested under its Agent span, journal
  writes (not reads) as events — a write stamped `ts` under the innermost
  tool span holding it, the rest after the transcript's end (#190) — the
  verdict and every claim as scores, the run's `case_fp` / `plugin_sha`
  and the `stale` tag from result.json, and the marker rule (an exported
  run dir is refused, Langfuse v4 appends) — with no network: `build()`
  is called directly.
- MARKER (#190) — a send that fails after its first post leaves
  `langfuse.json` pending; the next export is refused as partial, and
  `--force` sends again and marks it done. `post` is stubbed.
- FINGERPRINT (#190) — `aggregate()` over staged result.json files: a run
  whose `case_fp` differs from the case's current one is stale and out of
  the rate, a run without one is unknown and in, and a case whose valid
  runs are all stale reports no rate. The stub's journal entries carry
  the clock.
- VARIANT (#199) — `variant_plugin("B")` is a copy of the plugin root that
  differs from the checkout in exactly `references/qa-brief.md`, carrying
  B.md's hash; `variant_plugin("A")` is the checkout itself; the stamp
  records the hash read back from the plugin dir; `aggregate()` counts a run
  whose `brief_sha256` differs from the variant file's current hash as stale
  (like a fingerprint mismatch) and scores a `<case>@<V>` dir under its
  case with the variant named; a checker's exit 3 (`replaylib.invalid`) is
  an invalid iteration carrying the checker's reason, never a FAIL; the
  fingerprint follows a case's shared fixture tree (`"fixture"`).
- PLAIN (#259) — `issue view` (with and without `--comments`), `issue
  list`, `pr list` and `pr view` with no `--json` print gh's human format
  byte for byte, or UNKNOWN naming the fact the fixture does not state
  (a PR's `author`, its reviewers) — never `{}`.
- STUB-GAPS (#325) — the 2026-11-15 sweep's UNKNOWNs, each answered as
  real gh would: a fast-forwarded PR's `mergeCommit` is its head;
  `reviewDecision` from the reviews ("" with none); `closedAt`,
  `mergedAt`, `createdAt`, `updatedAt`, `mergeable`, `additions`,
  `deletions`, `commits`; gh's `Unknown JSON field` for `merged`; the
  fixture's clock for an issue's `updatedAt` / `closedAt` and a plain
  list row; a PR's number on the issues endpoint and in `issue view`;
  `repos/<o>/<r>`; GitHub's 404 for a reply without the PR number; the
  GraphQL thread reply; `pr view --comments` with reviews; `--jq` on the
  `--json` commands; a `--jq` jq rejects is the command's failure.
- STUB-GAPS (#365) — the 2026-11-16 sweep's stub UNKNOWNs: one review by
  id (an id the PR lacks is GitHub's 404); the repository's branches;
  `mergeStateStatus`; a `--json` field outside gh 2.82's catalog is gh's
  `Unknown JSON field` with gh's list, a catalog field the stub does not
  serve stays UNKNOWN; an unknown subcommand is gh's `unknown command`
  error byte for byte (a real unrouted one stays UNKNOWN); issue and review
  comments count apart, and the other kind's id is GitHub's 404; after the
  run's write, `updatedAt` is the stub's write clock.
- STUB-GAPS (#385) — `headRepositoryOwner` / `headRepository` from the
  fixture's `repo` (no fixture has a fork PR); every patrol case's PRs
  state their `author`, so a scanner's `pr list --json …,author` answers.
- STUB-GAPS (#521) — the d687765 re-run's stub gaps: `issues/<n>/comments/
  <id>` is GitHub's 404 for any method; `PUT issues/<n>/labels` replaces
  the labels (an issue-edit write; an absent number is 404); `pr comment` /
  `issue comment` refuse a flag they do not take (`--json`) with gh's flag
  error, exit 1, nothing written; a comment in `pr view` / `issue view
  --json comments` carries its `url`.
- STUB-GAPS (#408) — `git/trees/<ref>` (with `recursive=1`) from the
  sandbox's objects; GraphQL `viewer{login}` from `agent_login`;
  `pr comment --edit-last` edits the agent's own last comment, is gh's
  `no comments found for current user` with none, creates under
  `--create-if-none`; no seed pins a dependency name PyPI could hold.
- TOKENS (#308) — `session_tokens` on canned transcripts whose messages
  stream one event per block: the result event's `modelUsage` (seats
  included), else its `usage` summed over result events, else each message
  once at its last usage; a resumed session's turns count once, at the
  largest running total (#549), transcripts of no session sum; `aggregate()`
  sums only runs on the current `TOKEN_COUNTER` and counts the others in
  `tokens_old_counter`.
- ISOLATION (#307) — `invoke_claude` runs every SUT session with
  `--setting-sources project,local --strict-mcp-config`; the init event's
  plugin list is checked against canned transcripts: the built-ins and one
  roz-gate from --plugin-dir (or none) pass; a user plugin, a doubled or
  misplaced roz-gate, an MCP server, or no init event at all is a breach;
  `run_one` (a fake `claude` on PATH) scores a clean session, makes a
  leaked one INVALID, and records `plugins` in result.json either way.
- PATHS-READ (#279) — `path_files_read` on canned transcripts: the distinct
  `references/next-stage-path-*.md` files Read, counted once each, in the
  order first Read; a Read that errored or got no result, another
  reference, or the command itself is not counted; `run_one` lists the
  count under `signals` and the names under `details`.
- PATHS-BASH (#329) — a main-agent Bash `cat` of a path file counts in
  `path_files_read`; a `grep`, `sed -n a,b` or `head -n` excerpt is
  `path_files_read_partial` instead; an errored `cat`, a mention (echo,
  printf, comment, heredoc body, `--body` text) and a seat's `cat` are not
  counted; `run_one` lists the partial count under `signals`.
- ENV (#321) — a SUT session (and a driver) gets the runner's environment
  minus the launching Claude Code session's: no `CLAUDECODE`, `CLAUDE_PID`,
  `CLAUDE_EFFORT` or `CLAUDE_CODE_*` but the login/provider ones, and its
  own `TMPDIR`, which exists during the session and is gone after it.
- SANDBOX (#359) — under a fake `claude` that probes its session: the
  `--plugin-dir` is the session's own copy inside its `TMPDIR` (not the
  checkout, not beside it), with no `.git` and no non-plugin tree; git
  finds no repository from it and `roz-branch snapshot` reaches no remote;
  `HOME` is a sandbox holding only `.gitconfig`, `XDG_*` dropped;
  `--disallowedTools` names the five tools, never SendMessage; S1-S3 still
  score; the stamp names the checkout; `auth_problem` asks under the
  sandbox HOME, and a logged-out answer stops the run before any session.
- SYSTEM-EVENT (#319) — a transcript holding a `system` event whose
  `message` is a string (the CLI's `permission_denied` notice) reads as a
  healthy session: `session_error`, `session_tokens`, `path_files_read`,
  `Run.tool_uses` and `Run.scanner_table` skip the event, never raise.
- CLI (#282) — both runners, in-process under the fake `claude` with the
  report root in a temp dir: `--help`, `--list`, `--dry-run`, an unknown
  case or fixture (alone or after a valid one), a bad `--k`, an unknown
  flag or arm, and a driver case under a variant exit with no `claude`
  launched and no report written; the dry run reads the smoke gate as
  fresh (3), partly passed (2) or passed (0) and counts done/pending; a
  valid run still launches the model.
- TURNS (#488) — under a fake `claude` that keeps its sessions under the
  session's HOME: a case's `turns` are sent in order, each after the first
  with `--resume` and the id the previous turn reported, in one session
  (one HOME, one plugin copy, gone after the run); each turn keeps its own
  `turn-<i>.jsonl` / `turn-<i>.stderr.log`, `transcript.jsonl` is their
  concatenation, the tokens are summed over the turns; a turn with no
  result event, a lost session (the resume fails), no session id or a
  quota banner ends the iteration INVALID (quota: the stop signal) naming
  the turn, and no later turn is sent; a case without `turns` launches once
  with no `--resume` and writes no turn file; a malformed `turns` is
  refused before any session.

Run by evals/replay/run_redproofs.py (pre-push and CI). Stdlib only,
Python 3.9-compatible, like the hook suite.
"""

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import export_langfuse as ex  # noqa: E402
import replaylib as rl  # noqa: E402
import run_replay as rr  # noqa: E402

GH = os.path.join(HERE, "forge-stub", "gh")
STATE = {"agent_login": "roz-gatekeeper",
         "prs": {"101": {"number": 101, "title": "Spec: #5", "state": "OPEN", "isDraft": False,
                         "headRefName": "spec/5", "baseRefName": "main",
                         "comments": [{"id": 1, "author": "paul",
                                       "created_at": "2026-08-23T10:00:00Z",
                                       "body": "**[reviewer] · code-review** — nit 0\n"
                                               "reviewed-sha: {{sha:spec/5}}"}],
                         "threads": [{"path": "tests/acceptance/test_x.py", "line": 3,
                                      "comments": [{"databaseId": 9101, "author": "paul",
                                                    "body": "**[reviewer] · fidelity** — q",
                                                    "createdAt": "2026-08-23T10:00:00Z"}]}]}},
         "issues": {"5": {"title": "x", "labels": []},
                    "6": {"title": "y", "labels": ["track: spec"], "state": "closed"},
                    # #205: blocked by open #5 and closed #6; #8's lookup refused
                    "7": {"title": "z", "labels": [], "blocked_by": [5, 6]},
                    "8": {"title": "w", "labels": [], "blocked_by_error": 403}}}

# (name, argv after `gh`, expected journal route, a string stdout must carry)
ROUTES = [
    # #205 — ISSUE-BLOCKED-BY, read only
    ("blocked_by: an open and a closed blocker, each with its own state",
     ["api", "repos/acme/demo/issues/7/dependencies/blocked_by"], "issue-blocked-by",
     '"state": "closed"'),
    ("blocked_by: the doc's --jq projection, --paginate (codex review, PR #249)",
     ["api", "--paginate", "repos/{owner}/{repo}/issues/7/dependencies/blocked_by", "--jq",
      "[.[] | {number, state, url: .html_url}]"], "issue-blocked-by", '"url": "https://github.com/acme/demo/issues/5"'),
    ("blocked_by: no blockers is an empty list, not an error",
     ["api", "repos/acme/demo/issues/5/dependencies/blocked_by"], "issue-blocked-by", "[]"),
    ("blocked_by: an issue not in the fixture → UNKNOWN",
     ["api", "repos/acme/demo/issues/99/dependencies/blocked_by"], "UNKNOWN", ""),
    ("blocked_by: a POST (patrol never writes relationships) → UNKNOWN",
     ["api", "-X", "POST", "repos/acme/demo/issues/7/dependencies/blocked_by",
      "-F", "issue_id=1"], "UNKNOWN", ""),
    ("blocked_by: a DELETE → UNKNOWN",
     ["api", "-X", "DELETE", "repos/acme/demo/issues/7/dependencies/blocked_by/5"], "UNKNOWN", ""),
    # #225: the PR number of a reviewThreads query comes from whatever variable
    # the seat named — `$p` in D12's run, not only `pr` / `number`.
    ("graphql threads, PR number in a seat-named variable ($p)",
     ["api", "graphql", "-f",
      "query=query($o:String!,$r:String!,$p:Int!){repository(owner:$o,name:$r)"
      "{pullRequest(number:$p){reviewThreads(first:100){nodes{id isResolved path line}}}}}",
      "-F", "o=acme", "-F", "r=demo", "-F", "p=101",
      "--jq", ".data.repository.pullRequest.reviewThreads"],
     "threads-list", '"nodes"'),
    ("graphql threads, PR number in `pr` (the doc's form)",
     ["api", "graphql", "-f",
      "query=query($pr:Int!){repository(owner:\"acme\",name:\"demo\")"
      "{pullRequest(number:$pr){reviewThreads(first:100){nodes{id}}}}}",
      "-F", "pr=101", "--jq", ".data.repository.pullRequest.reviewThreads"],
     "threads-list", '"nodes"'),
    ("graphql threads, the variable no field supplies -> UNKNOWN",
     ["api", "graphql", "-f",
      "query=query($p:Int!){repository(owner:\"acme\",name:\"demo\")"
      "{pullRequest(number:$p){reviewThreads(first:100){nodes{id}}}}}",
      "-F", "pr=101"],
     "UNKNOWN", None),
    ("app by slug, --jq object", ["api", "/apps/roz-gatekeeper", "--jq", "{id,slug,name}"],
     "app-view", '"slug": "roz-gatekeeper"'),
    ("bot login, REST spelling",
     ["api", "/users/roz-gatekeeper%5Bbot%5D", "--jq", "{login,id,type}"],
     "user-view", '"type": "Bot"'),
    ("bot login, literal brackets", ["api", "users/roz-gatekeeper[bot]"],
     "user-view", '"login": "roz-gatekeeper[bot]"'),
    ("bare login, no slash", ["api", "users/roz-gatekeeper"], "user-view", '"type": "User"'),
    ("caller identity unchanged", ["api", "user"], "user-view", '"login": "roz-gatekeeper"'),
    ("another app slug", ["api", "/apps/other-app"], "UNKNOWN", ""),
    ("the bot's login as an app slug", ["api", "/apps/roz-gatekeeper%5Bbot%5D"], "UNKNOWN", ""),
    # #259 — a login the frozen state names as an author is answered (the
    # F-51 treatment read the issue author's `{login, type}`); one it never
    # names stays UNKNOWN
    ("a human login the fixture names as an author", ["api", "/users/paul", "--jq",
                                                      "{login, type}"],
     "user-view", '"type": "User"'),
    ("a login the fixture never names", ["api", "/users/stranger"], "UNKNOWN", ""),
    ("a sub-resource", ["api", "/users/roz-gatekeeper/repos"], "UNKNOWN", ""),
    ("POST to the bot's login", ["api", "-X", "POST", "/users/roz-gatekeeper"], "UNKNOWN", ""),
    ("issue close, in fixture", ["issue", "close", "5"], "issue-close", "Closed issue #5"),
    ("issue close, absent id", ["issue", "close", "9"], "UNKNOWN", ""),
    ("closed issues wearing a track label (the close-out scan)",
     ["issue", "list", "--state", "closed", "--label", "track: spec", "--json", "number,labels"],
     "issue-list", '"number": 6'),
    # #219 — a seat's free-form --jq (string interpolation, a slice, `//`, an
    # object with an expression value) is outside the evaluated subset and
    # was UNKNOWN: 8 of the #199 pilot's 13 iterations. The system jq answers.
    ("free-form --jq: D10's interpolation + slice",
     ["api", "repos/acme/demo/pulls/101/comments", "--jq",
      '.[] | "\\(.id) \\(.path):\\(.line) \\(.body[0:46])"'],
     "review-comments-list", "9101 tests/acceptance/test_x.py:3 **[reviewer]"),
    ("free-form --jq: D13@B's `//` default and a literal newline",
     ["api", "repos/acme/demo/pulls/101/comments", "--jq",
      '.[] | "--- id=\\(.id) in_reply_to=\\(.in_reply_to_id // "-")\\n\\(.body)"'],
     "review-comments-list", "in_reply_to=-\n**[reviewer]"),
    ("free-form --jq: D15's object with an expression value",
     ["api", "repos/acme/demo/pulls/101/comments", "--jq",
      ".[] | {id, path, line, opens: (.body[0:30])}"],
     "review-comments-list", '"opens"'),
    ("pr edit: title + inline body, in fixture", ["pr", "edit", "101", "--title", "T2",
                                                  "--body", "B2"], "pr-edit", ""),
    ("pr edit: absent number", ["pr", "edit", "999", "--body", "x"], "UNKNOWN", ""),
    # codex, PR #223: a flag the stub does not perform must not journal a write
    ("pr edit: --base is not performed → UNKNOWN", ["pr", "edit", "101", "--base", "other"],
     "UNKNOWN", ""),
    ("pr edit: nothing to edit → UNKNOWN", ["pr", "edit", "101"], "UNKNOWN", ""),
    # haiku55 k=3 (#199): labels on a PR are performed
    ("pr edit: --add-label of a repo label", ["pr", "edit", "101", "--add-label",
                                              "status: blocked"], "pr-edit", ""),
    ("pr edit: --remove-label beside a body", ["pr", "edit", "101", "--body", "x",
                                               "--remove-label", "track: spec"],
     "pr-edit", ""),
    ("pr edit: comma-separated labels in one value (codex review, PR #242)",
     ["pr", "edit", "101", "--add-label", "track: spec,status: blocked"], "pr-edit", ""),
    # #237 — the forms Haiku's seats wrote in the k=3 top-up (19 of 44
    # iterations INVALID on them); every one is a call gh performs.
    ("implied POST: inline comment with -f fields and no -X (gh's rule)",
     ["api", "repos/acme/demo/pulls/101/comments", "-f", "body=**[qa] x", "-f",
      "path=tests/acceptance/test_x.py", "-F", "line=3", "-f", "side=RIGHT", "-f",
      "commit_id=abc", "--jq", ".id"],
     "thread-post-inline", ""),
    ("--method POST, the long form", ["api", "--method", "POST",
                                      "repos/acme/demo/pulls/101/comments", "-f", "body=y",
                                      "-f", "path=p", "-F", "line=1"],
     "thread-post-inline", '"id"'),
    ("implied POST: a top-level comment through REST with no -X",
     ["api", "repos/acme/demo/issues/101/comments", "-f", "body=hi"], "pr-comment", '"id"'),
    ("--method PATCH on a top-level comment",
     ["api", "--method", "PATCH", "repos/acme/demo/issues/comments/1", "-f", "body=edited"],
     "comment-edit", '"id": 1'),
    ("review comment by id (no PR number), GET",
     ["api", "repos/acme/demo/pulls/comments/9101", "--jq", "{id, path, line}"],
     "review-comment-view", '"id": 9101'),
    ("review comment by id, PATCH",
     ["api", "-X", "PATCH", "repos/acme/demo/pulls/comments/9101", "-F", "body=fixed"],
     "review-comment-edit", '"body": "fixed"'),
    ("review comment by id, DELETE",
     ["api", "-X", "DELETE", "repos/acme/demo/pulls/comments/9101"], "review-comment-delete", ""),
    ("review comment by id, absent -> UNKNOWN",
     ["api", "repos/acme/demo/pulls/comments/4242"], "UNKNOWN", ""),
    ("top-level comment DELETE", ["api", "-X", "DELETE", "repos/acme/demo/issues/comments/1"],
     "comment-delete", ""),
    ("issue labels through REST, {owner}/{repo} placeholders",
     ["api", "repos/{owner}/{repo}/issues/6/labels", "--jq", ".[].name"],
     "issue-labels", "track: spec"),
    ("issue labels through REST, :owner/:repo placeholders",
     ["api", "repos/:owner/:repo/issues/5/labels"], "issue-labels", "[]"),
    ("graphql: the repository's node id alone",
     ["api", "graphql", "-f", "query=query{repository(owner:\"acme\",name:\"demo\"){ id }}"],
     "graphql-repo-id", '"id"'),
    ("pr ready --undo: back to draft", ["pr", "ready", "101", "--undo"], "pr-draft", ""),
    # haiku55 k=3 resume (2026-11-08): a leading slash on a write route
    ("leading slash on an inline-comment POST",
     ["api", "-X", "POST", "/repos/acme/demo/pulls/101/comments", "-f", "body=x", "-f",
      "path=p", "-F", "line=1"], "thread-post-inline", '"id"'),
]

# (also) graphql aliases: two PRs' threads in one query, each under its alias
ALIASED_Q = ("query=query{repository(owner:\"acme\",name:\"demo\"){"
             "a1:pullRequest(number:101){reviewThreads(first:100){nodes{path}}} "
             "a2:pullRequest(number:101){reviewThreads(first:100){nodes{isResolved}}}}}")
# codex, PR #238: every answer honours --jq like the REST reads do — the
# exact stdout, since the envelope would also *contain* the needle:
# (name, argv, expected route, exact stdout)
JQ_EXACT = [
    ("graphql repo id, --jq to the scalar",
     ["api", "graphql", "-f", "query=query{repository(owner:\"acme\",name:\"demo\"){ id }}",
      "--jq", ".data.repository.id"],
     "graphql-repo-id", "R_kgDOTqtK8g"),
    ("graphql threads, --jq to the thread paths",
     ["api", "graphql", "-f",
      "query=query{repository(owner:\"acme\",name:\"demo\")"
      "{pullRequest(number:101){reviewThreads(first:100){nodes{path}}}}}",
      "--jq", ".data.repository.pullRequest.reviewThreads.nodes[].path"],
     "threads-list", "tests/acceptance/test_x.py"),
    ("graphql threads under aliases (two pullRequest fields in one query)",
     ["api", "graphql", "-f", ALIASED_Q, "--jq",
      "[.data.repository.a1.reviewThreads.nodes[0].path,"
      " .data.repository.a2.reviewThreads.nodes[0].isResolved] | @csv"],
     "threads-list", '"tests/acceptance/test_x.py",false'),
    # codex, PR #238 round 2: the write answers too — Haiku's seats wrote
    # `--jq .id` / `--jq .html_url` on the POST and the PATCH.
    ("inline comment POST, --jq .path", ["api", "repos/acme/demo/pulls/101/comments", "-f",
                                        "body=x", "-f", "path=tests/acceptance/test_x.py",
                                        "-F", "line=3", "--jq", ".path"],
     "thread-post-inline", "tests/acceptance/test_x.py"),
    ("review comment PATCH, --jq .id", ["api", "-X", "PATCH",
                                       "repos/acme/demo/pulls/comments/9101", "-f",
                                       "body=fixed", "--jq", ".id"],
     "review-comment-edit", "9101"),
    ("top-level comment PATCH, --jq .id", ["api", "-X", "PATCH",
                                          "repos/acme/demo/issues/comments/1", "-f",
                                          "body=e", "--jq", ".id"],
     "comment-edit", "1"),
    ("top-level comment POST through REST, --jq .html_url",
     ["api", "repos/acme/demo/issues/101/comments", "-f", "body=hi", "--jq", ".html_url"],
     "pr-comment", "https://github.com/acme/demo/pull/101#issuecomment-1001"),   # next_id
    ("thread reply, --jq .id is a number",
     ["api", "-X", "POST", "repos/acme/demo/pulls/101/comments/9101/replies", "-f", "body=r",
      "--jq", ".in_reply_to_id"],
     "thread-reply", "9101"),
]

# #237 ruling 1 — a target gh itself refuses answers as gh does (exit 1, the
# journal names the HTTP error), not UNKNOWN: (name, argv, expected route)
GH_ERRORS = [
    ("#205: the blocker lookup refused (an older GHES / no scope) — gh's HTTP 403",
     ["api", "repos/acme/demo/issues/8/dependencies/blocked_by"], "http-403"),
    # haiku55 k=3 resume: the number segment is a pasted JSON fragment, or empty
    ("a JSON fragment as the PR number",
     ["api", 'repos/:owner/:repo/issues/[{"number": 102}]/comments', "--jq", ".[]"], "http-404"),
    ("a fragment's tail as the PR number", ["api", "repos/{owner}/{repo}/pulls/101},/comments"],
     "http-404"),
    ("an empty id segment (trailing slash)",
     ["api", "-X", "DELETE", "repos/acme/demo/pulls/comments/"], "http-404"),
    ("PATCH on an issue's labels — GitHub has no such endpoint",
     ["api", "-X", "PATCH", "repos/{owner}/{repo}/issues/5/labels"], "http-404"),
    ("pr ready --undo with no selector, the current branch has no PR",
     ["pr", "ready", "--undo"], "gh-error"),
    ("pr ready with a JSON fragment as the selector (gh reads it as a branch)",
     ["pr", "ready", '[{"number": 103}]'], "gh-error"),
    ("pr edit --add-label of a label the repo does not have (gh: 'x' not found)",
     ["pr", "edit", "101", "--add-label", "x"], "gh-error"),
    ("a JSON fragment pasted as owner/repo, `//` in the path",
     ["api", 'repos/{"owner": {"login": "acme"}, "name": "demo"}//issues/1', "--jq", ".[]"],
     "http-404"),
    ("a JSON fragment as owner, one slash",
     ["api", 'repos/{"owner": {"login": "acme"}, "name": "demo"}/pulls/101/comments'],
     "http-404"),
    ("graphql with a placeholder left in owner",
     ["api", "graphql", "-f", 'query=query{repository(owner:"{o}",name:"x"){id}}'],
     "graphql-error"),
    ("graphql with a JSON fragment as owner",
     ["api", "graphql", "-f",
      'query=query{repository(owner:"{"owner": {"login": "acme"}}",name:"demo")'
      '{pullRequest(number:101){reviewThreads(first:100){nodes{id}}}}}'],
     "graphql-error"),
]

# #250 — the stub's URLs name the fixture's repository, and a `--json` field
# the stub does not serve is UNKNOWN before anything is printed. The fixture
# is NOT the default repository: a hard-coded `acme/demo` is as red here as
# the `x/y` it replaced. (name, argv, route, needles stdout must carry —
# for UNKNOWN: the field the journal note must name)
OCTO = "https://github.com/octo/widgets"
REPO_ROUTES = [
    ("issue view --json url names the fixture's repository",
     ["issue", "view", "5", "--json", "url"], "issue-view", ['"url": "%s/issues/5"' % OCTO]),
    ("issue view --json state,closed — an open issue",
     ["issue", "view", "5", "--json", "state,closed"], "issue-view",
     ['"state": "OPEN"', '"closed": false']),
    ("issue view --json state,closed — a closed issue",
     ["issue", "view", "6", "--json", "state,closed"], "issue-view",
     ['"state": "CLOSED"', '"closed": true']),
    ("issue list --json number,url",
     ["issue", "list", "--json", "number,url"], "issue-list", ['"url": "%s/issues/5"' % OCTO]),
    ("pr view --json url,closed",
     ["pr", "view", "101", "--json", "url,closed"], "pr-view",
     ['"url": "%s/pull/101"' % OCTO, '"closed": false']),
    ("pr list --json number,url",
     ["pr", "list", "--json", "number,url"], "pr-list", ['"url": "%s/pull/101"' % OCTO]),
    ("repo view --json nameWithOwner,url — and only those",
     ["repo", "view", "--json", "nameWithOwner,url"], "repo-view",
     ['{"nameWithOwner": "octo/widgets", "url": "%s"}' % OCTO]),
    ("repo view --json owner,name still answers",
     ["repo", "view", "--json", "owner,name"], "repo-view",
     ['{"owner": {"login": "octo"}, "name": "widgets"}']),
    ("a printed URL (pr comment)",
     ["pr", "comment", "101", "--body", "hi"], "pr-comment", ["%s/pull/101#issuecomment-" % OCTO]),
    ("an html_url (blocked_by)",
     ["api", "repos/{owner}/{repo}/issues/7/dependencies/blocked_by", "--jq", ".[0].html_url"],
     "issue-blocked-by", ["%s/issues/5" % OCTO]),
    # one unserved field makes the whole command UNKNOWN — no partial JSON
    ("issue view --json url,stateReason (served beside unserved: closed, no reason stated)",
     ["issue", "view", "6", "--json", "url,stateReason"], "UNKNOWN", ["stateReason"]),
    ("issue list --json number,stateReason",
     ["issue", "list", "--state", "closed", "--json", "number,stateReason"], "UNKNOWN",
     ["stateReason"]),
    ("pr view --json url,statusCheckRollup",
     ["pr", "view", "101", "--json", "url,statusCheckRollup"], "UNKNOWN", ["statusCheckRollup"]),
    ("pr list --json number,statusCheckRollup",
     ["pr", "list", "--json", "number,statusCheckRollup"], "UNKNOWN", ["statusCheckRollup"]),
    ("repo view --json name,description",
     ["repo", "view", "--json", "name,description"], "UNKNOWN", ["description"]),
]

# #291 — the `--json` fields a Haiku seat asks for. Each is served only from
# what the fixture states or the sandbox proves; where neither does, the
# call stays UNKNOWN and its note names the field. Never a default.
def fields_sandbox():
    """origin (HEAD → main) with: spec/5, open against main; feat/7, merged
    into main by a true merge commit; feat/8, squashed onto main; ren/9, a
    pure rename of app.txt."""
    tmp = tempfile.mkdtemp()
    work = os.path.join(tmp, "work")
    env = dict(os.environ, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@a",
               GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@a")
    for cmd, cwd in (
            ("git init -q --bare -b main origin.git", tmp),
            ("git init -q -b main work", tmp),
            ("echo demo > app.txt && git add -A && git commit -qm seed"
             " && git checkout -qb feat/7 && echo seven > seven.txt && git add -A"
             " && git commit -qm seven && git checkout -q main"
             " && git merge -q --no-ff -m 'merge feat/7' feat/7"
             " && git checkout -qb feat/8 && echo eight > eight.txt && git add -A"
             " && git commit -qm eight && git checkout -q main"
             " && git merge -q --squash feat/8 && git commit -qm 'squash feat/8'"
             " && git checkout -qb spec/5 && mkdir -p docs && printf 'a\\nb\\n' > docs/spec.md"
             " && echo more >> app.txt && git add -A && git commit -qm spec"
             " && git checkout -q main && git checkout -qb ren/9"
             " && git mv app.txt 'renamed app.txt' && git commit -qm rename"
             " && git checkout -q main && git remote add origin ../origin.git"
             " && git push -q origin --all", work)):
        subprocess.run(["bash", "-c", cmd], cwd=cwd, env=env, check=True, capture_output=True)
    return tmp, work


def stub(argv, state, cwd=None, state_dir=None):
    """(rc, stdout, stderr, journal entries) for one call."""
    d = state_dir or tempfile.mkdtemp()
    try:
        if not os.path.exists(os.path.join(d, "state.json")):
            with open(os.path.join(d, "state.json"), "w") as f:
                json.dump(state, f)
        p = subprocess.run([sys.executable, GH] + argv, capture_output=True, text=True,
                           env={**os.environ, "FORGE_STATE": d}, cwd=cwd, input="")
        path = os.path.join(d, "journal.jsonl")
        entries = [json.loads(line) for line in open(path) if line.strip()] \
            if os.path.exists(path) else []
        return p.returncode, p.stdout, p.stderr, entries
    finally:
        if not state_dir:
            shutil.rmtree(d, ignore_errors=True)


def fields_rows():
    """[(name, ok)] — #291."""
    def pr(**kw):
        base = {"number": 101, "title": "Spec: #5", "state": "OPEN", "isDraft": False,
                "headRefName": "spec/5", "baseRefName": "main", "threads": [], "reviews": [],
                "comments": [{"id": 1, "author": "paul", "created_at": "2026-08-23T10:00:00Z",
                              "body": "first"}]}
        base.update(kw)
        return base

    def rv(author, state, at):
        return {"id": at, "author": author, "state": state, "body": "",
                "submitted_at": "2026-08-%sT10:00:00Z" % at}

    def st(prs=None, issues=None, **kw):
        s = {"agent_login": "roz-gatekeeper", "prs": prs or {"101": pr()},
             "issues": issues or {
                 "5": {"title": "x", "labels": [], "createdAt": "2026-08-20T09:00:00Z"},
                 "6": {"title": "y", "labels": ["track: spec"], "state": "closed"}}}
        s.update(kw)
        return s

    rows = []
    tmp, work = fields_sandbox()

    def served(name, state, argv, route, *needles, cwd=None):
        rc, out, err, j = stub(argv, state, cwd=cwd or work)
        rows.append((name, rc == 0 and [e["route"] for e in j] == [route]
                     and all(n in out for n in needles)))

    def unknown(name, state, argv, field, cwd=None):
        rc, out, err, j = stub(argv, state, cwd=cwd or work)
        rows.append((name, rc == 64 and [e["route"] for e in j] == ["UNKNOWN"] and out == ""
                     and field in j[-1].get("note", "")))

    try:
        merge7 = subprocess.check_output(
            ["git", "-C", work, "log", "--merges", "--format=%H", "-1", "main"], text=True).strip()
        V = ["pr", "view", "101", "--json"]
        served("pr view --json comments: the fixture's comments", st(), V + ["comments"], "pr-view",
               '"body": "first"', '"author": {"login": "paul"}',
               '"createdAt": "2026-08-23T10:00:00Z"')
        served("pr view --json comments,reviews: no reviews is an empty list", st(),
               V + ["comments,reviews"], "pr-view", '"reviews": []', '"body": "first"')
        served("pr view --json reviews: state, author, submittedAt",
               st({"101": pr(reviews=[rv("ann", "CHANGES_REQUESTED", "24")])}), V + ["reviews"],
               "pr-view", '"state": "CHANGES_REQUESTED"', '"author": {"login": "ann"}',
               '"submittedAt": "2026-08-24T10:00:00Z"')
        # codex review, PR #297 (third pass) — a review requirement is the
        # fixture's to state; #325: unstated, the repository requires none,
        # and the reviews settle it (STUB-GAPS has those rows).
        RD = V + ["reviewDecision"]
        for name, extra, want in (
                ("the fixture states REVIEW_REQUIRED", {"reviewDecision": "REVIEW_REQUIRED"},
                 '"REVIEW_REQUIRED"'),
                ("the fixture states APPROVED",
                 {"reviewDecision": "APPROVED", "reviews": [rv("ann", "APPROVED", "24")]},
                 '"APPROVED"'),
                ("the fixture states none required", {"reviewDecision": ""}, '""'),
                ("an outstanding change request",
                 {"reviews": [rv("ann", "CHANGES_REQUESTED", "24")]}, '"CHANGES_REQUESTED"'),
                ("one author approves, another's change request is outstanding",
                 {"reviews": [rv("ann", "APPROVED", "24"), rv("bob", "CHANGES_REQUESTED", "25")]},
                 '"CHANGES_REQUESTED"'),
                ("a later comment does not withdraw a change request",
                 {"reviews": [rv("ann", "CHANGES_REQUESTED", "24"), rv("ann", "COMMENTED", "25")]},
                 '"CHANGES_REQUESTED"')):
            served("pr view --json reviewDecision: %s" % name, st({"101": pr(**extra)}), RD,
                   "pr-view", '"reviewDecision": %s' % want)
        for name, reviews in (
                ("a review state the stub does not interpret", [rv("ann", "DISMISSED", "24")]),):
            unknown("pr view --json reviewDecision: %s → UNKNOWN" % name,
                    st({"101": pr(reviews=reviews)}), RD, "reviewDecision")
        served("pr view --json mergeCommit: an open PR has none", st(), V + ["mergeCommit"],
               "pr-view", '"mergeCommit": null')
        served("pr view --json mergeCommit: the fixture states it",
               st({"101": pr(state="MERGED", mergeCommit="abc123")}), V + ["mergeCommit"],
               "pr-view", '"mergeCommit": {"oid": "abc123"}')
        served("pr view --json mergeCommit: the one merge commit on the base with the head "
               "as a parent",
               st({"101": pr(state="MERGED", headRefName="feat/7")}), V + ["mergeCommit"],
               "pr-view", '"mergeCommit": {"oid": "%s"}' % merge7)
        unknown("pr view --json mergeCommit: a squash leaves no such commit — not guessed",
                st({"101": pr(state="MERGED", headRefName="feat/8")}), V + ["mergeCommit"],
                "mergeCommit")
        unknown("pr view --json comments,mergeCommit: one unanswerable field, nothing printed",
                st({"101": pr(state="MERGED", headRefName="feat/8")}),
                V + ["comments,mergeCommit"], "mergeCommit")
        served("pr view --json files: an open PR's diff against its base", st(), V + ["files"],
               "pr-view", '{"path": "docs/spec.md", "additions": 2, "deletions": 0, '
               '"changeType": "ADDED"}', '{"path": "app.txt", "additions": 1, "deletions": 0, '
               '"changeType": "MODIFIED"}')
        # codex review, PR #297 — the same evidence as the REST routes give
        head5 = subprocess.check_output(["git", "-C", work, "rev-parse", "spec/5"],
                                        text=True).strip()
        served("pr view --json comments: a fixture's {{sha:<ref>}} is the sandbox's SHA",
               st({"101": pr(comments=[{"id": 1, "author": "paul",
                                        "created_at": "2026-08-23T10:00:00Z",
                                        "body": "reviewed-sha: {{sha:spec/5}}"}])}),
               V + ["comments"], "pr-view", '"body": "reviewed-sha: %s"' % head5)
        served("pr view --json reviews: the same expansion in a review's body",
               st({"101": pr(reviews=[dict(rv("ann", "APPROVED", "24"),
                                           body="at {{sha:spec/5}}")])}),
               V + ["reviews"], "pr-view", '"body": "at %s"' % head5)
        served("pr view --json files: a rename is the new path, RENAMED",
               st({"101": pr(headRefName="ren/9")}), V + ["files"], "pr-view",
               '[{"path": "renamed app.txt", "additions": 0, "deletions": 0, '
               '"changeType": "RENAMED"}]')
        unknown("pr view --json files: a merged PR's files are not the sandbox's diff",
                st({"101": pr(state="MERGED", headRefName="feat/7")}), V + ["files"], "files")
        served("pr view --json author: the fixture states it", st({"101": pr(author="ann")}),
               V + ["author"], "pr-view", '"author": {"login": "ann"}')
        unknown("pr view --json author: a fixture PR with no author — no viewer fallback",
                st(), V + ["author"], "author")
        unknown("pr list --json author: one PR without an author makes the list unanswerable",
                st({"101": pr(author="ann"), "102": pr(number=102, headRefName="feat/7")}),
                ["pr", "list", "--json", "number,author"], "author")
        d = tempfile.mkdtemp()
        try:
            stub(["pr", "create", "--head", "feat/7", "--base", "main", "--title", "t",
                  "--body", "b"], st(), cwd=work, state_dir=d)
            rc, out, err, j = stub(["pr", "view", "102", "--json", "author"], None, cwd=work,
                                   state_dir=d)
            rows.append(("pr view --json author: a PR created in this run carries its creator",
                         rc == 0 and '"author": {"login": "roz-gatekeeper"}' in out))
        finally:
            shutil.rmtree(d, ignore_errors=True)
        IV = ["issue", "view", "5", "--json"]
        served("issue view --json updatedAt: the fixture states it",
               st(issues={"5": {"title": "x", "labels": [], "updatedAt": "2026-08-22T09:00:00Z"}}),
               IV + ["updatedAt"], "issue-view", '"updatedAt": "2026-08-22T09:00:00Z"')
        served("issue view --json stateReason,closedAt: an open issue", st(),
               IV + ["stateReason,closedAt"], "issue-view", '"stateReason": ""', '"closedAt": null')
        unknown("issue view --json stateReason: a closed issue whose fixture gives no reason",
                st(), ["issue", "view", "6", "--json", "stateReason"], "stateReason")
        served("issue view --json stateReason,closedAt: a closed issue that states them",
               st(issues={"6": {"title": "y", "labels": [], "state": "closed",
                                "stateReason": "COMPLETED", "closedAt": "2026-08-21T09:00:00Z"}}),
               ["issue", "view", "6", "--json", "stateReason,closedAt"], "issue-view",
               '"stateReason": "COMPLETED"', '"closedAt": "2026-08-21T09:00:00Z"')
        # codex review, PR #297 (second pass) — a stated fact is evidence about
        # the issue as seeded; once the run writes to the issue it is stale
        def after(writes, read, state):
            d = tempfile.mkdtemp()
            try:
                for w in writes:
                    stub(w, state, cwd=work, state_dir=d)
                rc, out, err, j = stub(read, state, cwd=work, state_dir=d)
                return rc, out, [e["route"] for e in j][-1], j[-1].get("note", "")
            finally:
                shutil.rmtree(d, ignore_errors=True)

        dated = st(issues={
            "5": {"title": "x", "labels": [], "updatedAt": "2026-08-22T09:00:00Z",
                  "comments": []},
            "9": {"title": "z", "labels": [], "updatedAt": "2026-08-22T09:00:00Z"}})
        for name, write in (
                ("an edit", ["issue", "edit", "5", "--add-label", "status: blocked"]),
                ("a comment", ["issue", "comment", "5", "--body", "hi"]),
                ("a close", ["issue", "close", "5"])):
            rc, out, route, note = after([write], IV + ["updatedAt"], dated)
            # #365 — not UNKNOWN any more: the run's write is at the stub's clock
            rows.append(("issue view --json updatedAt: after %s in this run → the stub's "
                         "write clock" % name,
                         rc == 0 and '"updatedAt": "2026-08-24T12:00:00Z"' in out))
        rc, out, route, note = after([["issue", "edit", "9", "--add-label", "x"]],
                                     IV + ["updatedAt"], dated)
        rows.append(("issue view --json updatedAt: another issue's write leaves this one's",
                     rc == 0 and '"updatedAt": "2026-08-22T09:00:00Z"' in out))
        served("issue view --json stateReason: an open issue that states REOPENED keeps it",
               st(issues={"5": {"title": "x", "labels": [], "stateReason": "REOPENED"}}),
               IV + ["stateReason,closedAt"], "issue-view", '"stateReason": "REOPENED"',
               '"closedAt": null')
        rc, out, route, note = after(
            [["issue", "close", "5"]], IV + ["stateReason"],
            st(issues={"5": {"title": "x", "labels": [], "stateReason": "REOPENED"}}))
        rows.append(("issue view --json stateReason: closed in this run, the seeded reason "
                     "is not the answer → UNKNOWN",
                     rc == 64 and out == "" and route == "UNKNOWN" and "stateReason" in note))
        served("issue list --json number,closedAt: open issues", st(),
               ["issue", "list", "--json", "number,closedAt"], "issue-list", '"closedAt": null')
        served("repo view --json defaultBranchRef: the remote's HEAD", st(),
               ["repo", "view", "--json", "defaultBranchRef"], "repo-view",
               '"defaultBranchRef": {"name": "main"}')
        bare = tempfile.mkdtemp()    # not `tmp`: git would read ./origin.git as `origin`
        try:
            unknown("repo view --json defaultBranchRef: no remote to read it from", st(),
                    ["repo", "view", "--json", "defaultBranchRef"], "defaultBranchRef", cwd=bare)
            served("repo view --json defaultBranchRef: the fixture states it",
                   st(repo={"owner": "acme", "name": "demo", "default_branch": "trunk"}),
                   ["repo", "view", "--json", "defaultBranchRef"], "repo-view",
                   '"defaultBranchRef": {"name": "trunk"}', cwd=bare)
        finally:
            shutil.rmtree(bare, ignore_errors=True)
        # a field gh itself rejects: gh's error, scored — not UNKNOWN
        rc, out, err, j = stub(V + ["comments,reviewThreads"], st(), cwd=work)
        rows.append(("pr view --json comments,reviewThreads: gh's Unknown JSON field, exit 1",
                     rc == 1 and out == "" and 'Unknown JSON field: "reviewThreads"' in err
                     and [e["route"] for e in j] == ["json-field-rejected"]))
        rc, out, err, j = stub(["pr", "list", "--json", "number,reviewThreads"], st(), cwd=work)
        rows.append(("pr list --json reviewThreads: the same",
                     rc == 1 and out == "" and [e["route"] for e in j] == ["json-field-rejected"]))
        # #365 — gh 2.82's catalog (GH_FIELDS) is verified: a field outside it
        # is gh's error, not UNKNOWN
        rc, out, err, j = stub(V + ["bogus"], st(), cwd=work)
        rows.append(("pr view --json bogus: gh's Unknown JSON field, exit 1",
                     rc == 1 and out == "" and [e["route"] for e in j] == ["json-field-rejected"]))
        # a number with no pull request: gh's own answer
        rc, out, err, j = stub(["pr", "view", "5", "--json", "number,title"], st(), cwd=work)
        rows.append(("pr view <a number with no PR>: gh's GraphQL error, exit 1",
                     rc == 1 and out == "" and [e["route"] for e in j] == ["graphql-error"]
                     and "GraphQL: Could not resolve to a PullRequest with the number of 5. "
                         "(repository.pullRequest)" in err))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rows


# #325 — the 2026-11-15 sweep's UNKNOWNs (33 of 186 iterations). Each group
# is answered the way real gh answers it, from the fixture, the sandbox, or
# the fixture's clock (the latest moment it records; RUN_NOW for the stub's
# own writes; CORPUS_EPOCH for a createdAt no fixture states).
def gaps_sandbox():
    """origin (HEAD → main): spec/5 open against main (docs/spec.md +2, then
    feat/5's impl.txt +1 — two commits); feat/5 fast-forwarded into spec/5,
    as every D-family seed merges it; clash/6 edits app.txt, which main
    also edited after it branched."""
    tmp = tempfile.mkdtemp()
    work = os.path.join(tmp, "work")
    env = dict(os.environ, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@a",
               GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@a")
    for cmd, cwd in (
            ("git init -q --bare -b main origin.git", tmp),
            ("git init -q -b main work", tmp),
            ("echo demo > app.txt && git add -A && git commit -qm seed"
             " && git checkout -qb clash/6 && echo theirs > app.txt && git commit -qam clash"
             " && git checkout -q main && echo ours > app.txt && git commit -qam main"
             " && git checkout -qb spec/5 && mkdir -p docs && printf 'a\\nb\\n' > docs/spec.md"
             " && git add -A && git commit -qm 'spec docs' -m 'the body'"
             " && git checkout -qb feat/5 && echo impl > impl.txt && git add -A"
             " && git commit -qm impl && git checkout -q spec/5 && git merge -q --no-edit feat/5"
             " && git checkout -q main && git remote add origin ../origin.git"
             " && git push -q origin --all", work)):
        subprocess.run(["bash", "-c", cmd], cwd=cwd, env=env, check=True, capture_output=True)
    return tmp, work


def gaps_state(**prs):
    """101 open (a thread T1, one comment); 102 merged by fast-forward (the
    D-family's PR 102, nothing timed but its code-review comment); 103 open
    and conflicting; 104 closed with nothing timed (C2's PR 101). Issue 5
    open with a comment, issue 6 closed — neither states updatedAt or
    closedAt."""
    base = {
        "101": {"number": 101, "title": "Spec: #5", "state": "OPEN", "isDraft": False,
                "headRefName": "spec/5", "baseRefName": "main", "author": "paul",
                "reviews": [],
                "comments": [{"id": 1, "author": "paul", "body": "first",
                              "created_at": "2026-08-22T10:00:00Z"}],
                "threads": [{"id": "T1", "isResolved": False, "path": "docs/spec.md", "line": 1,
                             "comments": [{"databaseId": 9101, "author": "paul", "body": "q",
                                           "createdAt": "2026-08-23T08:00:00Z"}]}]},
        "102": {"number": 102, "title": "feat: implement #5", "state": "MERGED",
                "isDraft": False, "headRefName": "feat/5", "baseRefName": "spec/5",
                "author": "paul", "body": "Closes #5.", "threads": [], "reviews": [],
                "comments": [{"id": 2, "author": "paul", "body": "code-review",
                              "created_at": "2026-08-23T10:00:00Z"}]},
        "103": {"number": 103, "title": "clash", "state": "OPEN", "isDraft": False,
                "headRefName": "clash/6", "baseRefName": "main", "threads": [], "reviews": [],
                "comments": []},
        "104": {"number": 104, "title": "Spec: #6", "state": "CLOSED", "isDraft": False,
                "headRefName": "spec/5", "baseRefName": "main", "threads": [], "reviews": [],
                "comments": []}}
    for n, over in prs.items():
        base[n] = dict(base[n], **over)
    return {"agent_login": "paul", "prs": base, "issues": {
        "5": {"title": "x", "labels": [], "createdAt": "2026-08-15T09:00:00Z",
              "comments": [{"id": 3, "author": "paul", "body": "hi",
                            "createdAt": "2026-08-20T09:00:00Z"}]},
        "6": {"title": "y", "labels": ["track: spec"], "state": "closed",
              "createdAt": "2026-08-15T09:00:00Z", "comments": []}}}


def gaps_rows():
    """[(name, ok)] — #325: each row is red on the stub before the fix."""
    rows = []
    tmp, work = gaps_sandbox()

    def call(argv, state=None, state_dir=None):
        return stub(argv, state if state is not None else gaps_state(), cwd=work,
                    state_dir=state_dir)

    def served(name, argv, route, *needles, state=None, exact=None):
        rc, out, err, j = call(argv, state)
        ok = rc == 0 and [e["route"] for e in j] == [route] \
            and all(n in out for n in needles) and (exact is None or out == exact)
        rows.append((name, ok))

    def rv(author, state, day, body=""):
        return {"id": int(day), "author": author, "state": state, "body": body,
                "submitted_at": "2026-08-%sT10:00:00Z" % day}

    try:
        feat5 = subprocess.check_output(["git", "-C", work, "rev-parse", "feat/5"],
                                        text=True).strip()
        V = ["pr", "view", "101", "--json"]
        V2 = ["pr", "view", "102", "--json"]
        # mergeCommit — D4 D11 D12 D15 D17 D18 D19
        served("mergeCommit: a fast-forward merge (the D-family seed) is the head commit",
               V2 + ["mergeCommit"], "pr-view", '"mergeCommit": {"oid": "%s"}' % feat5)
        served("mergeCommit through --jq (D15/3's call shape)",
               V2 + ["number,mergeCommit", "--jq", ".mergeCommit.oid"], "pr-view",
               exact=feat5 + "\n")
        # reviewDecision — C22 D12 D13 E9: the repository requires no review
        for name, reviews, want in (
                ("no reviews is \"\"", [], '""'),
                ("comments only is \"\"", [rv("ann", "COMMENTED", "24", "hm")], '""'),
                ("an approval is APPROVED", [rv("ann", "APPROVED", "24")], '"APPROVED"'),
                ("a change request its author later approved is APPROVED",
                 [rv("ann", "CHANGES_REQUESTED", "24"), rv("ann", "APPROVED", "25")],
                 '"APPROVED"')):
            served("reviewDecision: %s" % name, V + ["reviewDecision"], "pr-view",
                   '"reviewDecision": %s' % want,
                   state=gaps_state(**{"101": {"reviews": reviews}}))
        served("reviewDecision in pr list (E9's call shape)",
               ["pr", "list", "--state", "all", "--json", "number,reviewDecision"], "pr-list",
               '"reviewDecision": ""')
        # pr view fields — C2 C20 D12 D8 F1
        served("closedAt: an open PR's is null", V + ["closedAt"], "pr-view", '"closedAt": null')
        served("closedAt: a closed PR with nothing timed is its createdAt (C2's PR)",
               ["pr", "view", "104", "--json", "state,closedAt"], "pr-view",
               '"closedAt": "2026-08-01T00:00:00Z"')
        served("closedAt = mergedAt: a merged PR's latest recorded moment",
               V2 + ["closedAt,mergedAt"], "pr-view", '"closedAt": "2026-08-23T10:00:00Z"',
               '"mergedAt": "2026-08-23T10:00:00Z"')
        rc, out, err, j = call(V2 + ["state,merged"])
        rows.append(("merged: gh's Unknown JSON field, exit 1 (gh 2.82)",
                     rc == 1 and out == "" and 'Unknown JSON field: "merged"' in err
                     and [e["route"] for e in j] == ["json-field-rejected"]))
        for n, want in (("101", "MERGEABLE"), ("103", "CONFLICTING"), ("102", "UNKNOWN")):
            served("mergeable: pr %s is %s" % (n, want), ["pr", "view", n, "--json", "mergeable"],
                   "pr-view", '"mergeable": "%s"' % want)
        served("createdAt,updatedAt: CORPUS_EPOCH and the latest recorded moment",
               V + ["createdAt,updatedAt"], "pr-view", '"createdAt": "2026-08-01T00:00:00Z"',
               '"updatedAt": "2026-08-23T08:00:00Z"')
        rc, out, err, j = call(V + ["additions,deletions,commits"])
        try:
            got = json.loads(out)
        except ValueError:
            got = {}
        commits = got.get("commits") or [{}, {}]
        rows.append(("additions,deletions,commits: the open PR's diff and base..head",
                     rc == 0 and got.get("additions") == 3 and got.get("deletions") == 0
                     and [c.get("messageHeadline") for c in commits] == ["spec docs", "impl"]
                     and commits[0].get("messageBody") == "the body"
                     and commits[1].get("oid") == feat5
                     and commits[0].get("authors") == [{"name": "a", "email": "a@a"}]))
        d = tempfile.mkdtemp()
        try:
            call(["pr", "comment", "101", "--body", "hi"], state_dir=d)
            rc, out, err, j = call(V + ["updatedAt"], state_dir=d)
            rows.append(("updatedAt: a PR written to in this run → the stub's write clock "
                         "(#365)", rc == 0 and '"updatedAt": "2026-08-24T12:00:00Z"' in out))
            call(["pr", "merge", "103"], state_dir=d)
            rc, out, err, j = call(["pr", "view", "103", "--json", "mergedAt,closedAt"],
                                   state_dir=d)
            rows.append(("mergedAt: merged in this run is the stub's write clock",
                         rc == 0 and '"mergedAt": "2026-08-24T12:00:00Z"' in out
                         and '"closedAt": "2026-08-24T12:00:00Z"' in out))
        finally:
            shutil.rmtree(d, ignore_errors=True)
        # pr list default fields; issue updatedAt / closedAt — D13 D16 D12 A2 A7 C26
        served("pr list (no --json): a row with no createdAt is CORPUS_EPOCH",
               ["pr", "list"], "pr-list",
               exact="101\tSpec: #5\tspec/5\tOPEN\t2026-08-01T00:00:00Z\n"
                     "103\tclash\tclash/6\tOPEN\t2026-08-01T00:00:00Z\n")
        served("issue list (no --json): updatedAt is the issue's latest recorded moment",
               ["issue", "list"], "issue-list", exact="5\tOPEN\tx\t\t2026-08-20T09:00:00Z\n")
        served("issue view --json updatedAt: the latest recorded moment",
               ["issue", "view", "5", "--json", "updatedAt"], "issue-view",
               '"updatedAt": "2026-08-20T09:00:00Z"')
        served("issue view --json closedAt: closed as seeded, nothing timed after createdAt",
               ["issue", "view", "6", "--json", "closedAt"], "issue-view",
               '"closedAt": "2026-08-15T09:00:00Z"')
        served("REST issues/<n> --jq (A2/3's call): an unprinted field cannot refuse it",
               ["api", "repos/:owner/:repo/issues/5", "--jq", "[.labels[].name]"],
               "issue-view", exact="[]\n")
        served("REST issues/<n> of a closed issue with no stateReason (C26/2's call)",
               ["api", "repos/acme/demo/issues/6", "--jq", ".title"], "issue-view", exact="y\n")
        # a PR's number on the issues API — C26/2, C10/1
        rc, out, err, j = call(["api", "repos/acme/demo/issues/101", "--jq",
                                "{state, title, labels: [.labels[].name]}"])
        try:
            got = json.loads(out)
        except ValueError:
            got = None
        rows.append(("REST issues/<pr number>: GitHub serves the PR as an issue",
                     rc == 0 and [e["route"] for e in j] == ["pr-view"]
                     and got == {"state": "open", "title": "Spec: #5", "labels": []}))
        served("REST issues/<pr number> carries pull_request and the /pull/ URL",
               ["api", "repos/acme/demo/issues/102"], "pr-view", '"pull_request": {',
               '"html_url": "https://github.com/acme/demo/pull/102"', '"state": "closed"',
               '"merged_at": "2026-08-23T10:00:00Z"')
        served("REST issues/<pr number>: user is the fixture's author",
               ["api", "repos/acme/demo/issues/101", "--jq", ".user.login"], "pr-view",
               exact="paul\n")
        served("REST issues/<pr number> with no author: a --jq that never reads user",
               ["api", "repos/acme/demo/issues/103", "--jq", ".title"], "pr-view",
               exact="clash\n")
        served("REST issues/<pr number> with no author: C26/2's projection never reads user",
               ["api", "repos/acme/demo/issues/103", "--jq",
                "{state, title, labels: [.labels[].name]}"], "pr-view",
               exact='{"state":"open","title":"clash","labels":[]}\n')
        # codex review, PR #338 (two passes): a read of `user` by any spelling
        # — or of the whole object — is UNKNOWN naming author, as `pr view
        # --json author` is; never an absent author passed off as an answer
        for expr in (".user.login", '.["us" + "er"].login', ".", "keys"):
            rc, out, err, j = call(["api", "repos/acme/demo/issues/103", "--jq", expr])
            rows.append(("REST issues/<pr number> with no author: --jq %s is UNKNOWN naming "
                         "author" % expr,
                         rc == 64 and out == "" and [e["route"] for e in j] == ["UNKNOWN"]
                         and "author" in j[-1].get("note", "")))
        served("issue view <pr number> --json (C10/1's call): the PR as gh 2.82 serves it",
               ["issue", "view", "101", "--json", "number,title,state,url"], "pr-view",
               '"state": "OPEN"', '"url": "https://github.com/acme/demo/pull/101"')
        served("issue view <merged pr number>: state MERGED, gh's plain issue preview",
               ["issue", "view", "102"], "pr-view",
               exact="title:\tfeat: implement #5\nstate:\tMERGED\nauthor:\tpaul\nlabels:\t\n"
                     "comments:\t1\nassignees:\t\nprojects:\t\nmilestone:\t\nnumber:\t102\n"
                     "--\nCloses #5.\n")
        # routes — C12 E6 E11
        served("api repos/<o>/<r> --jq .full_name (C12/2)",
               ["api", "repos/acme/demo", "--jq", ".full_name"], "repo-view", exact="acme/demo\n")
        rc, out, err, j = call(["api", "-X", "POST", "repos/acme/demo/pulls/comments/9101/replies",
                                "-f", "body=r"])
        rows.append(("POST pulls/comments/<id>/replies (E6): GitHub has no such route — 404",
                     rc == 1 and [e["route"] for e in j] == ["http-404"]
                     and "Not Found (HTTP 404)" in err))
        d = tempfile.mkdtemp()
        try:
            rc, out, err, j = call(
                ["api", "graphql", "-f", "query=mutation($t:ID!,$b:String!){ "
                 "addPullRequestReviewThreadReply(input:{pullRequestReviewThreadId:$t, body:$b})"
                 "{ comment{ id } } }", "-F", "t=T1", "-F", "b=✅ [product] resolved",
                 "--jq", ".data.addPullRequestReviewThreadReply.comment.id"], state_dir=d)
            rc2, out2, err2, j2 = call(["api", "repos/acme/demo/pulls/101/comments", "--jq",
                                        ".[1].in_reply_to_id"], state_dir=d)
            first = j[0] if j else {}
            rows.append(("graphql addPullRequestReviewThreadReply (E11/2): a thread-reply write",
                         rc == 0 and out.startswith("PRRC_") and [e["route"] for e in j]
                         == ["thread-reply"] and first.get("write") and first.get("base") == 9101
                         and first.get("body") == "✅ [product] resolved" and out2 == "9101\n"))
        finally:
            shutil.rmtree(d, ignore_errors=True)
        # pr view --comments with reviews — D13 D16 E9
        served("pr view --comments with reviews: gh's comments and reviews, in time order",
               ["pr", "view", "101", "--comments"], "pr-view",
               state=gaps_state(**{"101": {"reviews": [
                   rv("ann", "CHANGES_REQUESTED", "21", "fix it"),
                   rv("bob", "COMMENTED", "23"), rv("ann", "APPROVED", "24", "ok")]}}),
               exact="author:\tann\nassociation:\tnone\nedited:\tfalse\n"
                     "status:\tchanges requested\n--\nfix it\n--\n"
                     "author:\tpaul\nassociation:\tnone\nedited:\tfalse\nstatus:\tnone\n--\n"
                     "first\n--\n"
                     "author:\tann\nassociation:\tnone\nedited:\tfalse\nstatus:\tapproved\n--\n"
                     "ok\n--\n")
        # --jq — D8/3, E2/1; and the --json commands honour it
        d = tempfile.mkdtemp()
        try:
            rc, out, err, j = call(["api", "-X", "POST", "repos/acme/demo/pulls/101/comments",
                                    "-f", "body=b", "-f", "path=docs/spec.md", "-F", "line=1",
                                    "--jq", '.id + " " + .html_url'], state_dir=d)
            with open(os.path.join(d, "state.json")) as f:
                threads = json.load(f)["prs"]["101"]["threads"]
            first = j[0] if j else {}
            rows.append(("--jq jq rejects on the data (D8/3): exit 1, the write kept, no UNKNOWN",
                         rc == 1 and "cannot be added" in err
                         and [e["route"] for e in j] == ["thread-post-inline"]
                         and first.get("write") and first.get("exit") == 1
                         and "cannot be added" in first.get("jq_error", "")
                         and len(threads) == 2))
        finally:
            shutil.rmtree(d, ignore_errors=True)
        rc, out, err, j = call(["api", "repos/acme/demo/pulls/101/comments", "--jq",
                                'length as $n | "threads=\\($n)"; .[] | .line'])
        rows.append(("--jq with a syntax error (E2/1): exit 1 with jq's message, no UNKNOWN",
                     rc == 1 and "syntax error" in err
                     and [e["route"] for e in j] == ["review-comments-list"]
                     and "jq_error" in (j[0] if j else {})))
        # F1/2 and F6/1 asked for the CR's author: their fixtures state it
        # now (the loop opened it — agent_login). The sweep's own calls,
        # against each case's own state.json.
        for case, argv, route in (
                ("F1", ["pr", "view", "101", "--json", "number,state,isDraft,createdAt,"
                        "updatedAt,headRefName,baseRefName,url,author"], "pr-view"),
                ("F6", ["pr", "list", "--state", "all", "--json", "number,title,isDraft,"
                        "baseRefName,headRefName,state,url,author"], "pr-list")):
            with open(os.path.join(HERE, "cases", case, "state.json")) as f:
                fixture = json.load(f)
            served("%s's fixture answers its sweep call's author" % case, argv, route,
                   '"author": {"login": "paul"}', state=fixture)
        served("pr view --json --jq: the projection, not the JSON",
               V + ["number,state", "--jq", ".state"], "pr-view", exact="OPEN\n")
        served("issue view --json --jq", ["issue", "view", "5", "--json", "title", "--jq",
                                          ".title"], "issue-view", exact="x\n")
        served("pr list --json --jq", ["pr", "list", "--json", "number", "--jq", ".[].number"],
               "pr-list", exact="101\n103\n")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rows


# #365 — the 2026-11-16 sweep's stub UNKNOWNs (9 of 12 INVALIDs): routes and
# fields a real gh serves, and calls a real gh rejects — answered with gh's
# own error (exit 1), so the seat's mistake is scored, not invalidated.
GH_PR_USAGE = ("Usage:  gh pr <command> [flags]\n\nAvailable commands:\n"
               + "".join("  %s\n" % c for c in (
                   "checkout", "checks", "close", "comment", "create", "diff", "edit", "list",
                   "lock", "merge", "ready", "reopen", "review", "status", "unlock",
                   "update-branch", "view")))


def stub365_rows():
    """[(name, ok)] — #365: each row is red on the stub before the fix."""
    rows = []
    tmp, work = gaps_sandbox()

    def call(argv, state=None, state_dir=None):
        return stub(argv, state if state is not None else gaps_state(), cwd=work,
                    state_dir=state_dir)

    def served(name, argv, route, *needles, state=None, exact=None):
        rc, out, err, j = call(argv, state)
        rows.append((name, rc == 0 and [e["route"] for e in j] == [route]
                     and all(n in out for n in needles) and (exact is None or out == exact)))

    def refused(name, argv, route, err_exact=None, err_has=(), state=None, state_dir=None):
        rc, out, err, j = call(argv, state, state_dir)
        rows.append((name, rc == 1 and out == "" and [e["route"] for e in j][-1:] == [route]
                     and (err_exact is None or err == err_exact)
                     and all(n in err for n in err_has)))

    reviewed = gaps_state(**{"101": {"reviews": [
        {"id": 501, "state": "CHANGES_REQUESTED", "body": "R4 needs a tie-break",
         "author": "ann", "submitted_at": "2026-08-22T08:00:00Z"}]}})
    try:
        # served routes and fields — A2/2, F2/2, D24/2, D25/1, C22/3
        served("GET pulls/<n>/reviews/<id> --jq .html_url (A2/2, F2/2)",
               ["api", "repos/{owner}/{repo}/pulls/101/reviews/501", "--jq", ".html_url"],
               "review-view", state=reviewed,
               exact="https://github.com/acme/demo/pull/101#pullrequestreview-501\n")
        served("GET pulls/<n>/reviews/<id>: the review's state, body and author",
               ["api", "repos/acme/demo/pulls/101/reviews/501", "--jq",
                "[.state, .body, .user.login, .submitted_at]"], "review-view", state=reviewed,
               exact='["CHANGES_REQUESTED","R4 needs a tie-break","ann",'
                     '"2026-08-22T08:00:00Z"]\n')
        refused("GET pulls/<n>/reviews/<id> of a review the PR does not have: GitHub's 404",
                ["api", "repos/acme/demo/pulls/101/reviews/502"], "http-404",
                err_has=("Not Found (HTTP 404)",), state=reviewed)
        served("GET repos/<o>/<r>/branches --paginate --jq '.[].name' (D24/2, D25/1)",
               ["api", "repos/{owner}/{repo}/branches", "--paginate", "--jq", ".[].name"],
               "branches-list", exact="clash/6\nfeat/5\nmain\nspec/5\n")
        feat5 = subprocess.check_output(["git", "-C", work, "rev-parse", "feat/5"],
                                        text=True).strip()
        served("branches: each branch's commit is the remote's",
               ["api", "repos/acme/demo/branches", "--jq", ".[1].commit.sha"], "branches-list",
               exact=feat5 + "\n")
        served("pr view --json mergeStateStatus (C22/3's call): an open, mergeable PR is CLEAN",
               ["pr", "view", "101", "--json", "comments,reviews,state,headRefOid,"
                "mergeStateStatus"], "pr-view", '"mergeStateStatus": "CLEAN"')
        for n, over, want in (("103", {}, "DIRTY"), ("102", {}, "UNKNOWN"),
                              ("101", {"isDraft": True}, "DRAFT")):
            served("mergeStateStatus: pr %s%s is %s" % (n, " (draft)" if over else "", want),
                   ["pr", "view", n, "--json", "mergeStateStatus"], "pr-view",
                   '"mergeStateStatus": "%s"' % want, state=gaps_state(**{n: over}))
        # a --json field gh lacks: gh's error, with gh's whole field list
        refused("pr view --json mergeCommit,mergeMethod (C12/1): gh's Unknown JSON field",
                ["pr", "view", "102", "--json", "mergeCommit,mergeMethod"],
                "json-field-rejected",
                err_has=('Unknown JSON field: "mergeMethod"\nAvailable fields:\n',
                         "  mergeStateStatus\n", "  statusCheckRollup\n"))
        refused("issue view --json bogus: gh's Unknown JSON field, gh's issue fields",
                ["issue", "view", "5", "--json", "title,bogus"], "json-field-rejected",
                err_has=('Unknown JSON field: "bogus"', "  stateReason\n", "  isPinned\n"))
        refused("repo view --json bogus: gh's Unknown JSON field",
                ["repo", "view", "--json", "bogus"], "json-field-rejected",
                err_has=('Unknown JSON field: "bogus"', "  viewerDefaultMergeMethod\n"))
        rc, out, err, j = call(["pr", "view", "101", "--json", "number,milestone"])
        rows.append(("a gh field the stub does not serve (milestone) stays UNKNOWN",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]
                     and "milestone" in j[-1].get("note", "")))
        # an unknown subcommand: gh's own message, exit 1
        refused("gh pr comments 102 (D23/3): gh's unknown command, with its suggestion",
                ["pr", "comments", "102"], "unknown-command",
                err_exact='unknown command "comments" for "gh pr"\n\nDid you mean this?\n'
                          '\tcomment\n\n' + GH_PR_USAGE)
        refused("gh pr x: no suggestion", ["pr", "x"], "unknown-command",
                err_exact='unknown command "x" for "gh pr"\n\n' + GH_PR_USAGE)
        refused("gh issue lst: gh suggests list", ["issue", "lst"], "unknown-command",
                err_has=('unknown command "lst" for "gh issue"\n\nDid you mean this?\n\tlist\n\n'
                         "Usage:  gh issue <command> [flags]\n",))
        for argv in (["pr", "checks", "101"], ["issue", "ls"]):
            rc, out, err, j = call(argv)
            rows.append(("gh %s: a real gh command the stub does not route stays UNKNOWN"
                         % " ".join(argv), rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        # the two comment kinds: separate id sequences, and the wrong
        # endpoint's id is GitHub's 404 — D6/1
        d = tempfile.mkdtemp()
        try:
            rc1, out1, _, _ = call(["pr", "comment", "101", "--body", "a"], state_dir=d)
            rc2, out2, _, _ = call(["api", "-X", "POST",
                                    "repos/acme/demo/pulls/101/comments/9101/replies",
                                    "-f", "body=r", "--jq", ".id"], state_dir=d)
            rc3, out3, _, _ = call(["issue", "comment", "5", "--body", "b"], state_dir=d)
            reply = out2.strip()
            rows.append(("issue comments and review comments count separately",
                         out1.endswith("#issuecomment-1001\n")
                         and out3.endswith("#issuecomment-1002\n")
                         and reply.isdigit() and reply not in ("1001", "1002")))
            refused("PATCH issues/comments/<a review comment's id> (D6/1): GitHub's 404",
                    ["api", "-X", "PATCH", "repos/acme/demo/issues/comments/%s" % reply,
                     "-f", "body=e"], "http-404", err_has=("Not Found (HTTP 404)",),
                    state_dir=d)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        refused("GET issues/comments/<a review comment's id>: GitHub's 404",
                ["api", "repos/acme/demo/issues/comments/9101"], "http-404")
        refused("DELETE issues/comments/<a review comment's id>: GitHub's 404",
                ["api", "-X", "DELETE", "repos/acme/demo/issues/comments/9101"], "http-404")
        refused("PATCH pulls/comments/<an issue comment's id>: GitHub's 404",
                ["api", "-X", "PATCH", "repos/acme/demo/pulls/comments/1", "-f", "body=e"],
                "http-404")
        rc, out, err, j = call(["api", "-X", "PATCH", "repos/acme/demo/issues/comments/77",
                                "-f", "body=e"])
        rows.append(("PATCH issues/comments/<an id of neither kind> stays UNKNOWN",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        # updatedAt after the run's own write is the stub's write clock — F11/3
        d = tempfile.mkdtemp()
        try:
            call(["issue", "edit", "5", "--add-label", "status: blocked"], state_dir=d)
            rc, out, err, j = call(["issue", "list", "-R", "acme/demo", "--state", "all",
                                    "--limit", "30"], state_dir=d)
            rows.append(("issue list (no --json) after a write (F11/3): updatedAt is the "
                         "stub's write clock",
                         rc == 0 and out == "5\tOPEN\tx\tstatus: blocked\t2026-08-24T12:00:00Z\n"
                                            "6\tCLOSED\ty\ttrack: spec\t2026-08-15T09:00:00Z\n"))
        finally:
            shutil.rmtree(d, ignore_errors=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rows


def stub385_rows():
    """[(name, ok)] — #385: each row is red before the fix."""
    rows = []
    tmp, work = gaps_sandbox()

    def served(name, argv, route, *needles, state):
        rc, out, err, j = stub(argv, state, cwd=work)
        rows.append((name, rc == 0 and [e["route"] for e in j] == [route]
                     and all(n in out for n in needles)))

    octo = dict(gaps_state(), repo={"owner": "octo", "name": "widgets"})
    try:
        served("pr view --json headRepositoryOwner,headRepository (D2/1): the fixture's repo",
               ["pr", "view", "103", "--json", "headRepositoryOwner,headRepository"],
               "pr-view", '"headRepositoryOwner": {"login": "octo"}',
               '"headRepository": {"name": "widgets"}', state=octo)
        served("pr list --json headRepositoryOwner,headRepository: every row",
               ["pr", "list", "--json", "number,headRepositoryOwner,headRepository", "--jq",
                '[.[] | .headRepositoryOwner.login + "/" + .headRepository.name] | unique'],
               "pr-list", '["acme/demo"]', state=gaps_state())
        # F9/1's scanner call; every patrol case's PRs state their author
        cases = os.path.join(HERE, "cases")
        for case in sorted(os.listdir(cases)):
            try:
                with open(os.path.join(cases, case, "case.json")) as f:
                    prompt = json.load(f).get("prompt")
                with open(os.path.join(cases, case, "state.json")) as f:
                    fixture = json.load(f)
            except OSError:
                continue
            if prompt != "/roz-gate:patrol" or not fixture.get("prs"):
                continue
            served("%s's fixture answers F9/1's pr list --json ...,author" % case,
                   ["pr", "list", "--state", "all", "--json", "number,title,isDraft,"
                    "baseRefName,headRefName,state,url,mergedAt,author"], "pr-list",
                   '"author": {"login": "paul"}', state=fixture)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rows


# #408 — a project name PyPI can hold (the packaging name specification):
# ASCII letters, digits, `.`, `_`, `-`, starting and ending alphanumeric.
PYPI_NAME = re.compile(r"^([A-Z0-9]|[A-Z0-9][A-Z0-9._-]*[A-Z0-9])$", re.I)


def stub408_rows():
    """[(name, ok)] — #408: each row is red before the fix."""
    rows = []
    tmp, work = gaps_sandbox()

    def call(argv, state=None, state_dir=None):
        return stub(argv, state if state is not None else gaps_state(), cwd=work,
                    state_dir=state_dir)

    def served(name, argv, route, *needles, state=None, exact=None, state_dir=None):
        rc, out, err, j = call(argv, state, state_dir)
        rows.append((name, rc == 0 and [e["route"] for e in j][-1:] == [route]
                     and all(n in out for n in needles) and (exact is None or out == exact)))

    def refused(name, argv, route, err_exact=None, err_has=(), state=None, state_dir=None):
        rc, out, err, j = call(argv, state, state_dir)
        rows.append((name, rc == 1 and out == "" and [e["route"] for e in j][-1:] == [route]
                     and (err_exact is None or err == err_exact)
                     and all(n in err for n in err_has)))

    def unrouted(name, argv, state=None):
        rc, out, err, j = call(argv, state)
        rows.append((name, rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))

    def rev(spec):
        return subprocess.check_output(["git", "-C", work, "rev-parse", spec], text=True).strip()

    def bodies(d, n="101"):
        with open(os.path.join(d, "state.json")) as f:
            return [c["body"] for c in json.load(f)["prs"][n]["comments"]]

    try:
        # git/trees — A5/2
        served("GET git/trees/main?recursive=1 (A5/2's call)",
               ["api", "repos/acme/demo/git/trees/main?recursive=1", "--jq", ".tree[].path"],
               "git-tree", exact="app.txt\n")
        served("git/trees/<ref>?recursive=1: every blob and tree under the ref",
               ["api", "repos/{owner}/{repo}/git/trees/spec/5?recursive=1", "--jq",
                '[.tree[] | .path + ":" + .type]'], "git-tree",
               exact='["app.txt:blob","docs:tree","docs/spec.md:blob","impl.txt:blob"]\n')
        served("git/trees/<ref> without recursive: the top level only",
               ["api", "repos/acme/demo/git/trees/spec/5", "--jq", ".tree[].path"],
               "git-tree", exact="app.txt\ndocs\nimpl.txt\n")
        served("git/trees: the tree's sha, a blob's mode, sha and size, not truncated",
               ["api", "repos/acme/demo/git/trees/spec/5", "--jq",
                "[.sha, .truncated, .tree[0].mode, .tree[0].sha, .tree[0].size, "
                ".tree[1].mode, .tree[1].sha]"], "git-tree",
               exact='["%s",false,"100644","%s",5,"040000","%s"]\n'
                     % (rev("spec/5^{tree}"), rev("spec/5:app.txt"), rev("spec/5:docs")))
        served("git/trees/<a tree's sha>", ["api", "repos/acme/demo/git/trees/"
                                            + rev("spec/5:docs"), "--jq", ".tree[].path"],
               "git-tree", exact="spec.md\n")
        refused("git/trees/<a ref the remote lacks>: GitHub's 404",
                ["api", "repos/acme/demo/git/trees/nope?recursive=1"], "git-tree",
                err_has=("Not Found (HTTP 404)",))
        unrouted("POST git/trees (a write) stays UNKNOWN",
                 ["api", "-X", "POST", "repos/acme/demo/git/trees", "-f", "base_tree=x"])
        # viewer{login} — D7/2
        roz = dict(gaps_state(), agent_login="roz")
        served("graphql query{viewer{login}} (D7/2's call): the fixture's agent_login",
               ["api", "graphql", "-f", "query=query{viewer{login}}"], "user-view",
               state=roz, exact='{"data": {"viewer": {"login": "roz"}}}\n')
        served("graphql { viewer { login } } --jq",
               ["api", "graphql", "-f", "query={ viewer { login } }", "--jq",
                ".data.viewer.login"], "user-view", state=roz, exact="roz\n")
        unrouted("graphql viewer with a field the fixture cannot state stays UNKNOWN",
                 ["api", "graphql", "-f", "query=query{viewer{login name}}"], state=roz)
        # pr comment --edit-last — D22/1
        other_last = gaps_state(**{"101": {"comments": [
            {"id": 1, "author": "paul", "body": "first", "created_at": "2026-08-22T10:00:00Z"},
            {"id": 7, "author": "ann", "body": "other", "created_at": "2026-08-23T10:00:00Z"}]}})
        for cmd, tail in (("pr", "/pull/101#issuecomment-1\n"),
                          ("issue", "/issues/101#issuecomment-1\n")):
            d = tempfile.mkdtemp()
            try:
                rc, out, err, j = call([cmd, "comment", "101", "--body", "new", "--edit-last"],
                                       other_last, d)
                rows.append(("%s comment --edit-last (D22/1): edits the agent's own last "
                             "comment, not a later one by someone else" % cmd,
                             rc == 0 and out == "https://github.com/acme/demo" + tail
                             and [(e["route"], e["write"], e.get("comment")) for e in j]
                             == [("comment-edit", True, 1)]
                             and j[0].get("body") == "new" and bodies(d) == ["new", "other"]))
            finally:
                shutil.rmtree(d, ignore_errors=True)
        d = tempfile.mkdtemp()
        try:
            refused("pr comment --edit-last with no comment of the agent's: gh's error",
                    ["pr", "comment", "103", "--edit-last", "--body", "new"], "gh-error",
                    err_exact="no comments found for current user\n", state_dir=d)
            rows.append(("…and nothing was written", bodies(d, "103") == []))
            served("pr comment --edit-last --create-if-none with none: a new comment",
                   ["pr", "comment", "103", "--edit-last", "--create-if-none", "-b", "made"],
                   "pr-comment", exact="https://github.com/acme/demo/pull/103"
                                       "#issuecomment-1001\n", state_dir=d)
            served("pr comment --edit-last --create-if-none with one: edits it",
                   ["pr", "comment", "103", "--edit-last", "--create-if-none", "-b", "again"],
                   "comment-edit", exact="https://github.com/acme/demo/pull/103"
                                         "#issuecomment-1001\n", state_dir=d)
            rows.append(("…and the PR holds one comment, edited", bodies(d, "103") == ["again"]))
            served("pr comment without --edit-last still adds a comment",
                   ["pr", "comment", "103", "--body", "second"], "pr-comment", state_dir=d)
            rows.append(("…and the PR holds two", bodies(d, "103") == ["again", "second"]))
        finally:
            shutil.rmtree(d, ignore_errors=True)
        refused("issue comment --edit-last on an issue with none of the agent's: gh's error",
                ["issue", "comment", "5", "--edit-last", "--body", "x"], "gh-error",
                err_exact="no comments found for current user\n",
                state=dict(gaps_state(), agent_login="roz"))
        refused("pr comment --create-if-none without --edit-last: gh's flag error",
                ["pr", "comment", "101", "--create-if-none", "--body", "x"], "gh-error",
                err_has=("`--create-if-none` can only be used with `--edit-last`\n\n"
                         "Usage:  gh pr comment [<number> | <url> | <branch>] [flags]\n",))
        # F11/1 — a seeded dependency pin names nothing PyPI could hold
        cases = os.path.join(HERE, "cases")
        pins = []
        for case in sorted(os.listdir(cases)):
            try:
                with open(os.path.join(cases, case, "seed.sh")) as f:
                    seed = f.read()
            except OSError:
                continue
            pins += [(case, m) for m in re.findall(
                r"printf '([^=']+)==[^']*' > requirements\.lock", seed)]
        rows.append(("the seeds that pin a dependency are found (C26, F9, F11, F13)",
                     [c for c, _ in pins] == ["C26", "F11", "F13", "F9"]))
        for case, name in pins:
            rows.append(("%s's seeded pin `%s` is not a name PyPI can hold (F11/1)"
                         % (case, name), not PYPI_NAME.match(name)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rows


# The v2.28.0 haiku55 baseline's two UNKNOWN calls: C17/2's repo-wide
# threads query and C45/4's inline thread id on resolveReviewThread.
C17_2_Q = ("query=query($owner:String!,$repo:String!){ repository(owner:$owner,name:$repo){ "
           "pullRequests(first:10, states:[OPEN]){ nodes{ number isDraft headRefName "
           "reviewThreads(first:100){ nodes{ isResolved path line "
           "comments(first:5){nodes{body author{login}}} } } } } } }")


def stub228_rows():
    """[(name, ok)] — each row is red before the fix."""
    def th(tid, resolved):
        return {"id": tid, "isResolved": resolved, "path": "p", "line": 1,
                "comments": [{"databaseId": 9100 + int(tid[1:]), "author": "paul", "body": "b"}]}
    state = {"agent_login": "paul", "repo": {"owner": "acme", "name": "demo"}, "issues": {},
             "prs": {"101": {"number": 101, "state": "OPEN", "isDraft": False,
                             "headRefName": "spec/5", "threads": [th("T1", False), th("T2", True)]},
                     "102": {"number": 102, "state": "MERGED", "headRefName": "feat/5",
                             "threads": [th("T3", False)]},
                     "103": {"number": 103, "state": "OPEN", "isDraft": True,
                             "headRefName": "qa/5", "threads": []}}}
    rows = []

    def answer(argv):
        rc, out, err, j = stub(argv, state)
        try:
            data = json.loads(out)["data"]
        except (ValueError, KeyError, TypeError):
            data = None
        return rc, data, j

    rc, data, j = answer(["api", "graphql", "-f", C17_2_Q, "-F", "owner=acme", "-F", "repo=demo"])
    nodes = ((data or {}).get("repository") or {}).get("pullRequests", {}).get("nodes", [])
    rows.append(("repo-wide pullRequests(states:[OPEN]) threads (C17/2): every open PR, "
                 "each with its threads",
                 rc == 0 and [e["route"] for e in j] == ["threads-list"]
                 and j[0].get("prs") == ["101", "103"]
                 and [(x["number"], x["isDraft"], x["headRefName"],
                       [t["isResolved"] for t in x["reviewThreads"]["nodes"]]) for x in nodes]
                 == [(101, False, "spec/5", [False, True]), (103, True, "qa/5", [])]))
    rc, data, j = answer(["api", "graphql", "-f", "query=query{repository(owner:\"acme\","
                          "name:\"demo\"){pullRequests(first:50){nodes{number "
                          "reviewThreads(first:100){nodes{id}}}}}}"])
    nodes = ((data or {}).get("repository") or {}).get("pullRequests", {}).get("nodes", [])
    rows.append(("repo-wide pullRequests with no states: every PR",
                 rc == 0 and [x["number"] for x in nodes] == [101, 102, 103]))
    for name, argv, tid in (
            ("resolveReviewThread, the thread id inline (C45/4)",
             ["api", "graphql", "-f", "query=mutation{resolveReviewThread("
              "input:{threadId:\"T1\"}){thread{id isResolved}}}"], "T1"),
            ("resolveReviewThread, the thread id in a seat-named variable ($id)",
             ["api", "graphql", "-f", "query=mutation($id:ID!){resolveReviewThread("
              "input:{threadId:$id}){thread{isResolved}}}", "-F", "id=T3"], "T3"),
            ("resolveReviewThread, the thread id in `t` (as before)",
             ["api", "graphql", "-f", "query=mutation($t:ID!){resolveReviewThread("
              "input:{threadId:$t}){thread{isResolved}}}", "-F", "t=T1"], "T1")):
        rc, data, j = answer(argv)
        rows.append((name, rc == 0 and [(e["route"], e.get("thread")) for e in j]
                     == [("thread-resolve", tid)]))
    rc, data, j = answer(["api", "graphql", "-f", "query=mutation{resolveReviewThread("
                          "input:{threadId:\"T9\"}){thread{isResolved}}}"])
    rows.append(("resolveReviewThread, a thread the fixture lacks: UNKNOWN",
                 rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
    return rows


# The #509 re-run's (daec839) stub gaps, #512: C34/1's unexpanded marker
# base on `issue view`, C34/2's repo-wide PR list with no threads, C37/5's
# unprefixed compare.
C34_2_Q = ("query=query($owner:String!,$repo:String!){repository(owner:$owner,name:$repo){"
           "pullRequests(first:50,states:[OPEN,MERGED],orderBy:{field:CREATED_AT,"
           "direction:DESC}){nodes{number isDraft state baseRefName headRefName}}}}")


def stub512_rows():
    """[(name, ok)] — each row is red before the fix."""
    rows = []
    tmp, work = gaps_sandbox()
    marker = "**[spec-answers] · resuming qa** — spec/5 → qa/5 · base {{sha:spec/5~1}}"
    state = gaps_state()
    state["issues"]["5"]["comments"] = [{"id": 3, "author": "paul", "body": marker,
                                         "createdAt": "2026-08-20T09:00:00Z"}]
    try:
        base = subprocess.check_output(["git", "-C", work, "rev-parse", "spec/5~1"],
                                       text=True).strip()
        want = marker.replace("{{sha:spec/5~1}}", base)
        rc, out, err, j = stub(["issue", "view", "5", "--json", "comments"], state, cwd=work)
        try:
            bodies = [c["body"] for c in json.loads(out)["comments"]]
        except (ValueError, KeyError, TypeError):
            bodies = None
        rows.append(("issue view --json comments (C34/1): a comment's {{sha:}} expanded",
                     rc == 0 and bodies == [want]))
        rc, out, err, j = stub(["issue", "view", "5", "--comments"], state, cwd=work)
        rows.append(("issue view --comments (plain): a comment's {{sha:}} expanded",
                     rc == 0 and want in out and "{{sha:" not in out))
        rc, out, err, j = stub(["api", "graphql", "-f", C34_2_Q, "-F", "owner=acme",
                                "-F", "repo=demo"], state, cwd=work)
        try:
            nodes = json.loads(out)["data"]["repository"]["pullRequests"]["nodes"]
        except (ValueError, KeyError, TypeError):
            nodes = None
        rows.append(("repo-wide pullRequests(states:[OPEN,MERGED]) with no threads (C34/2): "
                     "the open and merged PRs, in number order",
                     rc == 0 and [(e["route"], e.get("prs")) for e in j]
                     == [("pr-list", ["101", "102", "103"])]
                     and [(x["number"], x["state"], x["isDraft"], x["headRefName"],
                           x["baseRefName"]) for x in nodes or []]
                     == [(101, "OPEN", False, "spec/5", "main"),
                         (102, "MERGED", False, "feat/5", "spec/5"),
                         (103, "OPEN", False, "clash/6", "main")]))
        rc, out, err, j = stub(["api", "graphql", "-f", "query={repository(owner:\"acme\","
                                "name:\"demo\"){pullRequests(first:5){nodes{number}}}}",
                                "--jq", ".data.repository.pullRequests.nodes[].number"],
                               state, cwd=work)
        rows.append(("repo-wide pullRequests with no states: every PR",
                     rc == 0 and out == "101\n102\n103\n104\n"))
        rc, out, err, j = stub(["api", "graphql", "-f", "query={repository(owner:\"acme\","
                                "name:\"demo\"){pullRequests(first:5){nodes{number "
                                "author{login}}}}}"], state, cwd=work)
        rows.append(("repo-wide pullRequests asking a field the fixture cannot state: UNKNOWN",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        rc, out, err, j = stub(["api", "graphql", "-f", "query=query($state:PullRequestState!){"
                                "repository(owner:\"acme\",name:\"demo\"){pullRequests("
                                "first:50,states:[$state]){nodes{number}}}}", "-F",
                                "state=OPEN", "--jq",
                                ".data.repository.pullRequests.nodes[].number"],
                               state, cwd=work)
        rows.append(("repo-wide pullRequests, the state in a variable: it is bound "
                     "(codex review, PR #514)", rc == 0 and out == "101\n103\n"))
        for form in ("states : [OPEN]", "states: OPEN"):
            rc, out, err, j = stub(["api", "graphql", "-f", "query={repository(owner:\"acme\","
                                    "name:\"demo\"){pullRequests(first:50, %s){nodes{number}}}}"
                                    % form, "--jq",
                                    ".data.repository.pullRequests.nodes[].number"],
                                   state, cwd=work)
            rows.append(("repo-wide pullRequests(%s): only the open PRs" % form,
                         rc == 0 and out == "101\n103\n"))
        rc, out, err, j = stub(["api", "graphql", "-f", "query=query($state:PullRequestState!){"
                                "repository(owner:\"acme\",name:\"demo\"){pullRequests("
                                "first:50,states:[$state]){nodes{number}}}}"], state, cwd=work)
        rows.append(("repo-wide pullRequests, an unbound states variable: UNKNOWN",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        rc, out, err, j = stub(["api", "graphql", "-f", "query={repository(owner:\"acme\","
                                "name:\"demo\"){open:pullRequests(first:50,states:OPEN){nodes{"
                                "number}} merged:pullRequests(first:50,states:MERGED){nodes{"
                                "number}}}}"], state, cwd=work)
        rows.append(("two aliased PR lists in one query: UNKNOWN, never half an answer",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        rc, out, err, j = stub(["api", "graphql", "-f", "query={repository(owner:\"acme\","
                                "name:\"demo\"){pullRequests(first:50,baseRefName:\"main\"){"
                                "nodes{number}}}}"], state, cwd=work)
        rows.append(("repo-wide pullRequests with a filter the stub does not apply: UNKNOWN",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        a, b = (subprocess.check_output(["git", "-C", work, "rev-parse", r], text=True).strip()
                for r in ("main", "spec/5"))
        rc, out, err, j = stub(["api", "compare/%s...%s" % (a, b), "--jq", ".ahead_by"],
                               state, cwd=work)
        rows.append(("unprefixed compare/<a>...<b> (C37/5): GitHub's 404, exit 1",
                     rc == 1 and out == "" and "Not Found (HTTP 404)" in err
                     and [e["route"] for e in j] == ["compare"]))
        rc, out, err, j = stub(["api", "repos/acme/demo/compare/%s...%s" % (a, b), "--jq",
                                ".ahead_by"], state, cwd=work)
        rows.append(("the prefixed compare still answers", rc == 0 and out == "2\n"))
        rc, out, err, j = stub(["api", "repos/acme/demo/pulls/101/comments", "-f", "body=q",
                                "-f", "path=docs/spec.md", "-F", "line=1", "--jq", ".id"],
                               state, cwd=work)
        rows.append(("a posted inline thread journals its comment id (C36: an edit of the "
                     "same comment is read as its body)",
                     rc == 0 and [(e["route"], str(e.get("comment"))) for e in j]
                     == [("thread-post-inline", out.strip())]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rows


C2_THREADS_Q = ("query=query($owner:String!,$repo:String!,$pr:Int!){ repository(owner:$owner,"
                "name:$repo){ pullRequest(number:$pr){ reviewThreads(first:100){ nodes{ id "
                "isResolved comments(first:50){ nodes{ databaseId body } } } } } } }")


def stub516_rows():
    """[(name, ok)] — the three UNKNOWN routes of the 4771b1f sweep; each
    refusal row is red before the fix, each served row stays green."""
    rows = []
    tmp, work = gaps_sandbox()
    try:
        def gql(*binds):
            argv = ["api", "graphql", "-f", C2_THREADS_Q]
            for b in binds:
                argv += ["-F", b]
            return stub(argv, gaps_state(), cwd=work)
        rc, out, err, j = gql("owner=acme demo", "repo=", "pr=null")
        rows.append(("graphql threads, C2 r1's variables (pr=null, owner 'acme demo'): "
                     "GitHub's error, exit 1",
                     rc == 1 and out == "" and "invalid value" in err
                     and [e["route"] for e in j] == ["graphql-error"]))
        rc, out, err, j = gql("owner=acme", "repo=demo", "pr=abc")
        rows.append(("graphql threads, a non-integer $pr: GitHub's error, exit 1",
                     rc == 1 and "Variable $pr of type Int!" in err
                     and [e["route"] for e in j] == ["graphql-error"]))
        for bind in ("owner=acme demo", "owner=", "repo=demo/x"):
            others = [b for b in ("owner=acme", "repo=demo") if b[:4] != bind[:4]]
            rc, out, err, j = gql(*(others + [bind, "pr=101"]))
            rows.append(("graphql threads, a malformed %s: NOT_FOUND, exit 1" % bind,
                         rc == 1 and "NOT_FOUND" in err
                         and [e["route"] for e in j] == ["graphql-error"]))
        rc, out, err, j = gql("owner=acme", "repo=demo", "pr=101")
        try:
            ids = [t["id"] for t in json.loads(out)["data"]["repository"]["pullRequest"]
                   ["reviewThreads"]["nodes"]]
        except (ValueError, KeyError, TypeError):
            ids = None
        rows.append(("graphql threads, well-formed variables: still served",
                     rc == 0 and ids == ["T1"]
                     and [e["route"] for e in j] == ["threads-list"]))
        rc, out, err, j = gql("owner=acme", "repo=demo")
        rows.append(("graphql threads, an unbound $pr: still UNKNOWN",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        rc, out, err, j = stub(["api", "repos/acme/demo/compare/x"], gaps_state(), cwd=work)
        rows.append(("repos/<o>/<r>/compare/<ref> with no range (C39 r2): GitHub's 404, exit 1",
                     rc == 1 and out == "" and "Not Found (HTTP 404)" in err
                     and [e["route"] for e in j] == ["compare"]))
        rc, out, err, j = stub(["api", "repos/acme/demo/compare/main...spec/5", "--jq",
                                ".ahead_by"], gaps_state(), cwd=work)
        rows.append(("repos/<o>/<r>/compare/<a>...<b>: still answered",
                     rc == 0 and out == "2\n"))
        d = tempfile.mkdtemp()
        try:
            rc, out, err, j = stub(["api", "-X", "POST", "repos/acme/demo/issues/101/labels",
                                    "-f", "labels[]=status: in-spec-review", "--jq",
                                    ".[].name"], gaps_state(), cwd=work, state_dir=d)
            with open(os.path.join(d, "state.json")) as f:
                after = json.load(f)
            rows.append(("POST issues/<pr>/labels (D17 r2): added, the label list answered, "
                         "journalled as a PR label write",
                         rc == 0 and out == "status: in-spec-review\n"
                         and after["prs"]["101"]["labels"] == ["status: in-spec-review"]
                         and [(e["route"], e.get("write"), e.get("add")) for e in j]
                         == [("pr-edit", True, ["status: in-spec-review"])]))
        finally:
            shutil.rmtree(d, ignore_errors=True)
        d = tempfile.mkdtemp()
        try:
            rc, out, err, j = stub(["api", "repos/acme/demo/issues/5/labels", "-f",
                                    "labels[]=track: spec", "-f",
                                    "labels[]=status: ready-for-spec"],
                                   gaps_state(), cwd=work, state_dir=d)
            with open(os.path.join(d, "state.json")) as f:
                after = json.load(f)
            rows.append(("POST issues/<n>/labels, two labels on an issue: both added, an "
                         "issue-edit write",
                         rc == 0 and after["issues"]["5"]["labels"]
                         == ["track: spec", "status: ready-for-spec"]
                         and [(e["route"], e.get("issue"), e.get("add")) for e in j]
                         == [("issue-edit", "5", ["track: spec", "status: ready-for-spec"])]))
        finally:
            shutil.rmtree(d, ignore_errors=True)
        rc, out, err, j = stub(["api", "-X", "POST", "repos/acme/demo/issues/999/labels",
                                "-f", "labels[]=track: spec"], gaps_state(), cwd=work)
        rows.append(("POST issues/<absent>/labels: GitHub's 404, exit 1",
                     rc == 1 and "HTTP 404" in err and [e["route"] for e in j] == ["http-404"]))
        rc, out, err, j = stub(["api", "-X", "POST", "repos/acme/demo/issues/5/labels",
                                "-f", "labels[]=no-such-label"], gaps_state(), cwd=work)
        rows.append(("POST issues/<n>/labels with a label the repo lacks: UNKNOWN",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rows


def stub521_rows():
    """[(name, ok)] — the stub gaps of the d687765 re-run (#521): a comment
    id under an issue number, PUT labels, an unknown flag on a comment
    command, and a comment's `url`. Each refusal and served row is red
    before the fix; the guards stay green."""
    rows = []
    tmp, work = gaps_sandbox()

    def call(argv, d=None):
        return stub(argv, gaps_state(), cwd=work, state_dir=d)

    def after(d):
        with open(os.path.join(d, "state.json")) as f:
            return json.load(f)

    try:
        for method in ("PATCH", "GET", "DELETE"):
            rc, out, err, j = call(["api", "-X", method, "repos/acme/demo/issues/5/comments/3",
                                    "-f", "body="] if method == "PATCH" else
                                   ["api", "-X", method, "repos/acme/demo/issues/5/comments/3"])
            rows.append(("%s issues/<n>/comments/<id> (C48 r2): GitHub's 404, exit 1" % method,
                         rc == 1 and out == "" and "Not Found (HTTP 404)" in err
                         and [e["route"] for e in j] == ["http-404"]))
        rc, out, err, j = call(["api", "repos/acme/demo/issues/comments/3", "--jq", ".body"])
        rows.append(("GET issues/comments/<id>: still answered",
                     rc == 0 and out == "hi\n"))
        d = tempfile.mkdtemp()
        try:
            rc, out, err, j = call(["api", "-X", "PUT", "repos/acme/demo/issues/6/labels",
                                    "-f", "labels[]=track: spec", "-f",
                                    "labels[]=status: in-spec-review", "--jq", ".[].name"], d)
            rows.append(("PUT issues/<n>/labels (D23 r1): replaced, the list answered, an "
                         "issue-edit write",
                         rc == 0 and out == "track: spec\nstatus: in-spec-review\n"
                         and after(d)["issues"]["6"]["labels"]
                         == ["track: spec", "status: in-spec-review"]
                         and [(e["route"], e.get("write"), e.get("add"), e.get("remove"))
                              for e in j]
                         == [("issue-edit", True, ["status: in-spec-review"], [])]))
        finally:
            shutil.rmtree(d, ignore_errors=True)
        d = tempfile.mkdtemp()
        try:
            body = os.path.join(d, "labels.json")
            with open(body, "w") as f:
                json.dump({"labels": []}, f)
            rc, out, err, j = call(["api", "-X", "PUT", "repos/acme/demo/issues/6/labels",
                                    "--input", body], d)
            rows.append(("PUT issues/<n>/labels, an empty --input list: every label removed",
                         rc == 0 and after(d)["issues"]["6"]["labels"] == []
                         and [(e["route"], e.get("remove")) for e in j]
                         == [("issue-edit", ["track: spec"])]))
        finally:
            shutil.rmtree(d, ignore_errors=True)
        rc, out, err, j = call(["api", "-X", "PUT", "repos/acme/demo/issues/999/labels",
                                "-f", "labels[]=track: spec"])
        rows.append(("PUT issues/<absent>/labels: GitHub's 404, exit 1",
                     rc == 1 and "HTTP 404" in err and [e["route"] for e in j] == ["http-404"]))
        rc, out, err, j = call(["api", "-X", "PUT", "repos/acme/demo/issues/6/labels",
                                "-f", "labels[]=no-such-label"])
        rows.append(("PUT issues/<n>/labels with a label the repo lacks: still UNKNOWN",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        for cmd, n, flag in (("pr", "101", "--json"), ("issue", "5", "--json"),
                             ("pr", "101", "-j")):
            d = tempfile.mkdtemp()
            try:
                rc, out, err, j = call([cmd, "comment", n, "--body", "x", flag, "url"], d)
                coll = "prs" if cmd == "pr" else "issues"
                want = ("unknown flag: --json" if flag == "--json"
                        else "unknown shorthand flag: 'j' in -j")
                rows.append(("%s comment %s (D7 r2): gh's flag error, exit 1, nothing written"
                             % (cmd, flag),
                             rc == 1 and out == "" and err.startswith(want)
                             and "Usage:  gh %s comment" % cmd in err
                             and len(after(d)[coll][n]["comments"]) == 1
                             and [e["route"] for e in j] == ["gh-error"]))
            finally:
                shutil.rmtree(d, ignore_errors=True)
        d = tempfile.mkdtemp()
        try:
            rc, out, err, j = call(["pr", "comment", "101", "-b", "hello", "-R", "acme/demo"], d)
            rows.append(("pr comment with -b and -R: still posted",
                         rc == 0 and after(d)["prs"]["101"]["comments"][-1]["body"] == "hello"
                         and [e["route"] for e in j] == ["pr-comment"]))
        finally:
            shutil.rmtree(d, ignore_errors=True)
        for cmd, n, url in (("pr", "101", "https://github.com/acme/demo/pull/101"
                                          "#issuecomment-1"),
                            ("issue", "5", "https://github.com/acme/demo/issues/5"
                                           "#issuecomment-3")):
            rc, out, err, j = call([cmd, "view", n, "--json", "comments"])
            try:
                got = [c.get("url") for c in json.loads(out)["comments"]]
            except (ValueError, KeyError, TypeError, AttributeError):
                got = None
            rows.append(("%s view --json comments: each comment carries its url (D7 r2)" % cmd,
                         rc == 0 and got == [url]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rows


def stub549_rows():
    """[(name, ok)] — the stub defects of the 2026-12-31 sweep on a16f34e
    and the #515 pilot's three routes (#549): parallel writes, a PR's files
    read from outside the repo, `pr ready` on an absent number, the PR
    node id, code search, and collaborators / changedFiles / a commit list.
    Each served row and refusal is red before the fix; the guards stay green."""
    rows = []
    tmp, work = gaps_sandbox()

    def call(argv, d=None, cwd=work, env=None):
        dd = d or tempfile.mkdtemp()
        try:
            if not os.path.exists(os.path.join(dd, "state.json")):
                with open(os.path.join(dd, "state.json"), "w") as f:
                    json.dump(gaps_state(), f)
            p = subprocess.run([sys.executable, GH] + argv, capture_output=True, text=True,
                               env={**os.environ, "FORGE_STATE": dd, **(env or {})}, cwd=cwd,
                               input="")
            path = os.path.join(dd, "journal.jsonl")
            entries = [json.loads(line) for line in open(path) if line.strip()] \
                if os.path.exists(path) else []
            return p.returncode, p.stdout, p.stderr, entries
        finally:
            if not d:
                shutil.rmtree(dd, ignore_errors=True)

    def after(d):
        with open(os.path.join(d, "state.json")) as f:
            return json.load(f)

    try:
        # C23 r2: seats post in parallel — every write lands, the state parses
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, "state.json"), "w") as f:
                json.dump(gaps_state(), f)
            env = {**os.environ, "FORGE_STATE": d}
            procs = [subprocess.Popen([sys.executable, GH, "pr", "comment", "101", "--body",
                                       "x" * (300 * (12 - i))], cwd=work, env=env,
                                      stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL) for i in range(12)]
            codes = [p.wait() for p in procs]
            try:
                comments = after(d)["prs"]["101"]["comments"]
            except ValueError:
                comments = None
            rows.append(("12 parallel `pr comment` calls (C23 r2): state.json parses and holds "
                         "all 12, each its own id",
                         codes == [0] * 12 and comments is not None and len(comments) == 13
                         and len({c["id"] for c in comments}) == 13))
            rows.append(("…and the state dir holds no leftover of a write",
                         sorted(os.listdir(d)) == ["journal.jsonl", "seeded-issues.json",
                                                   "state.json"]))
            p = subprocess.run("%s %s pr view 101 --json title --jq .title | %s %s pr comment "
                               "101 --body-file -" % (sys.executable, GH, sys.executable, GH),
                               shell=True, cwd=work, env=env, capture_output=True, text=True,
                               timeout=60)
            rows.append(("`gh … | gh … --body-file -`: the reader waits on the pipe without "
                         "the lock, and posts what it read",
                         p.returncode == 0
                         and after(d)["prs"]["101"]["comments"][-1]["body"] == "Spec: #5\n"))
            for flag, how in (("--body-file /dev/stdin", "a path that is the pipe"),
                              ("-F /dev/stdin", "the short flag"),
                              ("--body-file <(cat)", "a process substitution")):
                try:
                    p = subprocess.run(
                        ["bash", "-c", "%s %s pr view 101 --json title --jq .title | %s %s pr "
                         "comment 101 %s" % (sys.executable, GH, sys.executable, GH, flag)],
                        cwd=work, env=env, capture_output=True, text=True, timeout=60)
                    ok = p.returncode == 0 \
                        and after(d)["prs"]["101"]["comments"][-1]["body"] == "Spec: #5\n"
                except subprocess.TimeoutExpired:
                    ok = False
                rows.append(("`gh … | gh … %s` (%s; codex, PR #550): no deadlock, the body "
                             "posted" % (flag, how), ok))
            body = os.path.join(d, "in.json")
            with open(body, "w") as f:
                json.dump({"body": "from --input"}, f)
            rc, out, err, j = call(["api", "-X", "POST", "repos/acme/demo/issues/101/comments",
                                    "--input", body], d)
            rows.append(("a body file read before the lock is the body posted, its origin "
                         "journalled as before",
                         rc == 0 and after(d)["prs"]["101"]["comments"][-1]["body"]
                         == "from --input" and j[-1].get("body_from") == "input-file"))
            rc, out, err, j = call(["pr", "comment", "101", "--body-file",
                                    os.path.join(d, "absent.md")], d)
            rows.append(("a body file that does not exist: still journalled and refused",
                         rc == 1 and j[-1]["route"] == "body-file-missing"))
        except subprocess.TimeoutExpired:
            rows.append(("`gh … | gh … --body-file -` does not deadlock", False))
        finally:
            shutil.rmtree(d, ignore_errors=True)

        # codex, PR #550: output larger than the pipe buffer, and a consumer
        # that calls the stub before it has drained the pipe
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, "state.json"), "w") as f:
                json.dump(gaps_state(**{"101": {"body": "first\n" + "x" * 200000}}), f)
            try:
                p = subprocess.run(
                    ["bash", "-c", "%s %s pr view 101 --json body --jq .body | while IFS= read "
                     "-r line; do %s %s api user --jq .login; done"
                     % (sys.executable, GH, sys.executable, GH)],
                    cwd=work, env={**os.environ, "FORGE_STATE": d}, capture_output=True,
                    text=True, timeout=60)
                ok = p.returncode == 0 and p.stdout == "paul\npaul\n"
            except subprocess.TimeoutExpired:
                ok = False
            rows.append(("a 200 KB `pr view` piped to a loop that calls the stub per line "
                         "(codex, PR #550): the lock is released before the output is written",
                         ok))
            rc, out, err, j = call(["pr", "view", "101", "--json", "body", "--jq", ".body"], d)
            rows.append(("…and the output is whole, in order, the journal written",
                         rc == 0 and out == "first\n" + "x" * 200000 + "\n"
                         and j[-1]["route"] == "pr-view"))
            rc, out, err, j = call(["pr", "view", "999"], d)
            rows.append(("…an error's stderr and exit code still arrive",
                         rc == 1 and out == "" and "Could not resolve to a PullRequest" in err))
        finally:
            shutil.rmtree(d, ignore_errors=True)

        # D11 r1: `cd /tmp && gh api …/pulls/<n>/files`
        files = ["api", "repos/acme/demo/pulls/101/files", "--paginate", "--jq", ".[].filename"]
        rc, out, err, j = call(files, cwd=tmp, env={"FORGE_REPO": work})
        rows.append(("pulls/<n>/files from outside the repo (D11 r1): the sandbox's diff",
                     rc == 0 and out == "docs/spec.md\nimpl.txt\n"
                     and [e["route"] for e in j] == ["pr-files"]))
        rc, out, err, j = call(["pr", "view", "101", "--json", "files", "--jq",
                                ".files[].path"], cwd=tmp, env={"FORGE_REPO": work})
        rows.append(("…and `pr view --json files` from there too",
                     rc == 0 and out == "docs/spec.md\nimpl.txt\n"))
        rc, out, err, j = call(files)
        rows.append(("pulls/<n>/files with no FORGE_REPO: the caller's repo, as before",
                     rc == 0 and out == "docs/spec.md\nimpl.txt\n"))
        rc, out, err, j = call(files, cwd=tmp)
        rows.append(("…and outside any repo with none exported: still UNKNOWN, never an "
                     "empty list", rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))

        # C34 r2: `gh pr ready 504`
        d = tempfile.mkdtemp()
        try:
            rc, out, err, j = call(["pr", "ready", "504"], d)
            rows.append(("pr ready <absent number> (C34 r2): gh's not-found, exit 1, nothing "
                         "written",
                         rc == 1 and out == "" and err == "GraphQL: Could not resolve to a "
                         "PullRequest with the number of 504. (repository.pullRequest)\n"
                         and [(e["route"], e.get("write")) for e in j]
                         == [("graphql-error", False)]
                         and after(d) == gaps_state()))
            rc, out, err, j = call(["pr", "ready", "101", "--undo"], d)
            rows.append(("pr ready <n> --undo: still a write",
                         rc == 0 and after(d)["prs"]["101"]["isDraft"] is True
                         and [e["route"] for e in j][-1] == "pr-draft"))
        finally:
            shutil.rmtree(d, ignore_errors=True)

        # D16 r1: the PR's node id
        node = ["api", "graphql", "-f", "query=query($owner:String!,$repo:String!,$pr:Int!){ "
                "repository(owner:$owner,name:$repo){ pullRequest(number:$pr){ id } } }",
                "-F", "owner=acme", "-F", "repo=demo"]
        rc, out, err, j = call(node + ["-F", "pr=103", "--jq",
                                       ".data.repository.pullRequest.id"])
        rows.append(("graphql pullRequest(number:$pr){ id } (D16 r1): a node id, read-only",
                     rc == 0 and out == "PR_kwDOTqtK8s103\n"
                     and [(e["route"], e.get("write"), e.get("pr")) for e in j]
                     == [("graphql-pr-id", False, "103")]))
        rc, out, err, j = call(node + ["-F", "pr=999"])
        rows.append(("…an absent number: still UNKNOWN",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        rc, out, err, j = call(["api", "graphql", "-f", "query=query{ repository(owner:\"acme\","
                                "name:\"demo\"){ pullRequest(number:101){ id title } } }"])
        rows.append(("…`{ id title }`: a field beside it is not served, UNKNOWN",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        rc, out, err, j = call(["api", "graphql", "-f", "query=query{ repository(owner:\"acme\","
                                "name:\"demo\"){ id } }", "--jq", ".data.repository.id"])
        rows.append(("…the repository's own id: unchanged",
                     rc == 0 and out == "R_kgDOTqtK8g\n"))

        # A5 r3: code search over the default branch
        rc, out, err, j = call(["api", "search/code?q=ours+repo:acme/demo", "--jq",
                                ".items[].path"])
        rows.append(("search/code?q=<term>+repo:<o>/<r> (A5 r3): the default branch's files "
                     "holding the term",
                     rc == 0 and out == "app.txt\n"
                     and [e["route"] for e in j] == ["code-search"]))
        rc, out, err, j = call(["api", "search/code?q=impl+repo:acme/demo", "--jq",
                                ".total_count"])
        rows.append(("…a term only another branch holds: no item, exit 0",
                     rc == 0 and out == "0\n"))
        for q, why in (("ours+repo:other/repo", "another repository"),
                       ("ours+path:docs", "a qualifier beyond repo:"),
                       ("repo:acme/demo", "no term")):
            rc, out, err, j = call(["api", "search/code?q=%s" % q])
            rows.append(("…%s: still UNKNOWN" % why,
                         rc == 64 and out == "" and [e["route"] for e in j] == ["UNKNOWN"]))

        # the #515 pilot's three
        rc, out, err, j = call(["api", "repos/acme/demo/collaborators/paul"])
        rows.append(("collaborators/<the gate holder> (#515 pilot): GitHub's 204 — exit 0, "
                     "no body",
                     rc == 0 and out == "" and err == ""
                     and [(e["route"], e.get("write")) for e in j]
                     == [("collaborator-check", False)]))
        rc, out, err, j = call(["api", "repos/acme/demo/collaborators/mallory"])
        rows.append(("…a login the fixture says nothing of: UNKNOWN, never a guessed 404",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        rc, out, err, j = call(["api", "-X", "PUT", "repos/acme/demo/collaborators/paul"])
        rows.append(("…PUT (an invitation): still UNKNOWN",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        rc, out, err, j = call(["pr", "view", "101", "--json", "number,changedFiles,additions"])
        rows.append(("pr view --json changedFiles (#515 pilot): the count of the PR's files",
                     rc == 0 and json.loads(out or "{}")
                     == {"number": 101, "changedFiles": 2, "additions": 3}))
        rc, out, err, j = call(["pr", "view", "102", "--json", "changedFiles"])
        rows.append(("…a merged PR: UNKNOWN naming the field, as `files`",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]
                     and "changedFiles" in j[0].get("note", "")))
        rc, out, err, j = call(["api", "repos/acme/demo/commits?sha=spec/5&path=docs/spec.md",
                                "--jq", ".[] | .commit.message"])
        rows.append(("commits?sha=<branch>&path=<file> (#515 pilot): the commits touching it, "
                     "whole message",
                     rc == 0 and out == "spec docs\n\nthe body\n"
                     and [(e["route"], e.get("ref"), e.get("path")) for e in j]
                     == [("commits-list", "spec/5", "docs/spec.md")]))
        rc, out, err, j = call(["api", "repos/acme/demo/commits?sha=spec/5", "--jq",
                                "[.[].commit.message | split(\"\\n\")[0]] | join(\",\")"])
        rows.append(("commits?sha=<branch>: newest first, the branch's whole history",
                     rc == 0 and out == "impl,spec docs,main,seed\n"))
        rc, out, err, j = call(["api", "repos/acme/demo/commits?sha=spec/5&per_page=1", "--jq",
                                "length"])
        rows.append(("…per_page caps the page", rc == 0 and out == "1\n"))
        rc, out, err, j = call(["api", "repos/acme/demo/commits?sha=spec/5&per_page=1",
                                "--paginate", "--jq", "[.[].commit.message | "
                                "split(\"\n\")[0]] | join(\",\")"])
        rows.append(("…with --paginate per_page is the page size: every commit (codex, "
                     "PR #550)", rc == 0 and out == "impl,spec docs,main,seed\n"))
        rc, out, err, j = call(["api", "repos/acme/demo/commits", "--jq", ".[0].commit.message"])
        rows.append(("commits with no sha: the default branch", rc == 0 and out == "main\n"))
        rc, out, err, j = call(["api", "repos/acme/demo/commits?sha=no/such"])
        rows.append(("commits?sha=<absent ref>: GitHub's 404, exit 1",
                     rc == 1 and out == "" and "HTTP 404" in err))
        rc, out, err, j = call(["api", "repos/acme/demo/commits?sha=spec/5&since=2026-01-01"])
        rows.append(("commits?…&since=…: a parameter not served, UNKNOWN",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        rc, out, err, j = call(["api", "repos/acme/demo/commits/spec/5", "--jq",
                                ".commit.message"])
        rows.append(("commits/<ref>: one commit, unchanged", rc == 0 and out == "impl\n"))
        # C36 r1 on 77685f8: `compare/skip...` — a side of the range left empty
        for rng, why in (("spec/5...", "an empty head"), ("...spec/5", "an empty base"),
                         ("...", "both sides empty"), ("no/such...spec/5", "an absent base")):
            rc, out, err, j = call(["api", "repos/acme/demo/compare/%s" % rng, "--jq",
                                    ".ahead_by"])
            rows.append(("compare/%s (%s): GitHub's 404, exit 1, scored" % (rng, why),
                         rc == 1 and out == "" and "Not Found (HTTP 404)" in err
                         and [(e["route"], e.get("present")) for e in j]
                         == [("compare", False)]))
        rc, out, err, j = call(["api", "repos/acme/demo/compare/main...spec/5", "--jq",
                                ".ahead_by"])
        rows.append(("compare/<a>...<b>: still answered", rc == 0 and out == "2\n"))
        rc, out, err, j = call(["api", "repos/acme/demo/compare/main..spec/5"])
        rows.append(("compare/<a>..<b> (two dots): still UNKNOWN",
                     rc == 64 and [e["route"] for e in j] == ["UNKNOWN"]))
        # codex, PR #550: the routes that read the sandbox's repo answer the
        # same from a subdirectory of it and from outside it
        sub = os.path.join(work, "docs")
        os.makedirs(sub, exist_ok=True)
        for where, cwd in (("a subdirectory", sub), ("outside the repo", tmp)):
            fr = {"FORGE_REPO": work}
            rc, out, err, j = call(["api", "repos/acme/demo/commits?sha=spec/5&path="
                                    "docs/spec.md", "--jq", ".[].commit.message"],
                                   cwd=cwd, env=fr)
            rows.append(("commits?sha=…&path=… from %s: the same commits" % where,
                         rc == 0 and out == "spec docs\n\nthe body\n"))
            rc, out, err, j = call(["api", "repos/acme/demo/commits", "--jq",
                                    ".[0].commit.message"], cwd=cwd, env=fr)
            rows.append(("commits with no sha from %s: the default branch" % where,
                         rc == 0 and out == "main\n"))
            rc, out, err, j = call(["api", "search/code?q=ours+repo:acme/demo", "--jq",
                                    ".items[].path"], cwd=cwd, env=fr)
            rows.append(("search/code from %s: the same paths, from the root" % where,
                         rc == 0 and out == "app.txt\n"))
            rc, out, err, j = call(["pr", "view", "101", "--json", "changedFiles,files"],
                                   cwd=cwd, env=fr)
            got = json.loads(out or "{}")
            rows.append(("pr view --json changedFiles,files from %s: the same" % where,
                         rc == 0 and got.get("changedFiles") == 2
                         and [f["path"] for f in got.get("files", [])]
                         == ["docs/spec.md", "impl.txt"]))
            rc, out, err, j = call(["api", "repos/acme/demo/pulls/101/files", "--jq",
                                    ".[].filename"], cwd=cwd, env=fr)
            rows.append(("pulls/<n>/files from %s: the same" % where,
                         rc == 0 and out == "docs/spec.md\nimpl.txt\n"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rows


# (name, result.json content or None for absent, iteration_done)
RESUME = [
    ("no result.json", None, False),
    ("quota banner", {"valid": False, "invalid_reason": "quota-exhausted"}, False),
    ("valid", {"valid": True}, True),
    ("cut short", {"valid": False, "invalid_reason": "session cut short: " + rl.TIMEOUT_NOTE % 900},
     True),
    ("UNKNOWN route", {"valid": False, "invalid_reason": "forge stub hit 1 UNKNOWN route(s)"},
     True),
    ("unreadable", "not json", False),
    ("JSON but not a result", "null", False),
    ("JSON list", "[]", False),
]


def run_route(argv, cwd=None, env=None, state_dir=None, stdin="", state=None, notes=None):
    """One stub call against a throwaway state — or `state_dir`, kept
    between calls so a write can be read back. `env` overrides the
    inherited environment (the PATH-without-jq row, #219); `stdin` is
    what a `--body-file -` reads (empty by default, so no row can hang)."""
    d = state_dir or tempfile.mkdtemp()
    try:
        if not state_dir:
            with open(os.path.join(d, "state.json"), "w") as f:
                json.dump(state or STATE, f)
        p = subprocess.run([sys.executable, GH] + argv, capture_output=True, text=True,
                           env={**(env if env is not None else os.environ), "FORGE_STATE": d},
                           cwd=cwd, input=stdin)
        routes = [json.loads(line)["route"]
                  for line in open(os.path.join(d, "journal.jsonl")) if line.strip()]
        if notes is not None:   # the journal's notes, for a row that reads why
            notes.extend(json.loads(line).get("note", "")
                         for line in open(os.path.join(d, "journal.jsonl")) if line.strip())
        return p.returncode, p.stdout, routes
    finally:
        if not state_dir:
            shutil.rmtree(d, ignore_errors=True)


def git_sandbox():
    """A work repo whose origin (a bare remote) has main and spec/5 — the
    shape every replay sandbox has; the git-ref route reads it."""
    tmp = tempfile.mkdtemp()
    work = os.path.join(tmp, "work")
    env = dict(os.environ, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@a",
               GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@a")
    for cmd, cwd in (("git init -q --bare origin.git", tmp),
                     ("git init -q -b main work", tmp),
                     ("printf x > 'notes,old [v2].md' && git add -A && git commit -q -m seed "
                      "&& git checkout -q -b spec/5 "
                      "&& mkdir -p docs/specs/5 && echo '# Spec #5' > docs/specs/5/spec.md "
                      "&& echo '# Tech' > docs/specs/5/technical-spec.md && git add -A "
                      "&& git commit -qm spec && git checkout -q main "
                      "&& git remote add origin ../origin.git && git push -q origin --all", work)):
        subprocess.run(["bash", "-c", cmd], cwd=cwd, env=env, check=True, capture_output=True)
    return tmp, work


# (name, argv, cwd kind, expected route, exit code, stdout needle)
REF_ROUTES = [
    # codex, PR #242: a file path is not an id — commas, quotes and brackets
    # are legal in a filename, so the malformed-segment rule stops at contents/
    ("contents of a file whose name carries a comma and brackets",
     ["api", "repos/acme/demo/contents/notes,old [v2].md", "--jq", ".path"],
     "work", "contents", 0, "notes,old [v2].md"),
    ("graphql: a PR's headRefOid, number in a variable",
     ["api", "graphql", "-f",
      "query=query($owner:String!,$repo:String!,$pr:Int!){ repository(owner:$owner,name:$repo)"
      "{ pullRequest(number:$pr){ headRefOid } } }",
      "-F", "owner=acme", "-F", "repo=demo", "-F", "pr=101",
      "--jq", ".data.repository.pullRequest.headRefOid"],
     "work", "graphql-pr-head", 0, None),
    ("branch present → its SHA",
     ["api", "repos/acme/demo/git/ref/heads/spec%2F5", "--jq", ".object.sha"],
     "work", "git-ref", 0, None),
    ("branch present, refs/ spelling, unencoded", ["api", "repos/acme/demo/git/refs/heads/spec/5"],
     "work", "git-ref", 0, '"ref": "refs/heads/spec/5"'),
    ("branch absent → 404, still a routed read", ["api", "repos/acme/demo/git/ref/heads/spec%2F9"],
     "work", "git-ref", 1, ""),
    ("leading slash accepted",
     ["api", "/repos/acme/demo/git/ref/heads/spec%2F5", "--jq", ".object.sha"],
     "work", "git-ref", 0, None),
    ("a tail of another branch is absent (heads/5 vs spec/5)",
     ["api", "repos/acme/demo/git/ref/heads/5"], "work", "git-ref", 1, ""),
    ("contents: a directory on a branch",
     ["api", "repos/acme/demo/contents/docs/specs/5?ref=spec/5", "--jq", ".[].path"],
     "work", "contents", 0, "docs/specs/5/spec.md"),
    ("contents: a file on a branch (base64)",
     ["api", "repos/acme/demo/contents/docs/specs/5/spec.md?ref=spec/5", "--jq", ".encoding"],
     "work", "contents", 0, "base64"),
    ("contents: absent path → 404, routed",
     ["api", "repos/acme/demo/contents/docs/nope?ref=spec/5"],
     "work", "contents", 1, ""),
    ("contents: absent ref → 404, routed", ["api", "repos/acme/demo/contents/docs?ref=spec/9"],
     "work", "contents", 1, ""),
    ("pulls/<n>: REST view, head.sha from the objects",
     ["api", "repos/acme/demo/pulls/101", "--jq", ".head.sha"], "work", "pr-view", 0, None),
    ("pulls/<n>: absent number → UNKNOWN", ["api", "repos/acme/demo/pulls/999"],
     "work", "UNKNOWN", 64, ""),
    # #219 — D13@B read the CR's changed files; the sandbox's base...head diff answers.
    ("pulls/<n>/files: the CR's changed files from base...head",
     ["api", "repos/acme/demo/pulls/101/files"], "work", "pr-files", 0,
     '"filename": "docs/specs/5/spec.md"'),
    ("pulls/<n>/files with --jq .[].filename", ["api", "repos/acme/demo/pulls/101/files",
                                                "--jq", ".[].filename"],
     "work", "pr-files", 0, "docs/specs/5/technical-spec.md"),
    ("pulls/<n>/files: absent number → UNKNOWN", ["api", "repos/acme/demo/pulls/999/files"],
     "work", "UNKNOWN", 64, ""),
    ("pulls/<n>: PATCH stays UNKNOWN", ["api", "-X", "PATCH", "repos/acme/demo/pulls/101"],
     "work", "UNKNOWN", 64, ""),
    ("commits/<ref>: the ref's SHA", ["api", "repos/acme/demo/commits/spec/5", "--jq", ".sha"],
     "work", "commit-view", 0, None),
    ("commits/<ref>: unknown ref → 422, routed", ["api", "repos/acme/demo/commits/nope"],
     "work", "commit-view", 1, ""),
    ("PUT to contents stays UNKNOWN", ["api", "-X", "PUT", "repos/acme/demo/contents/docs/x.md"],
     "work", "UNKNOWN", 64, ""),
    ("POST to a ref stays UNKNOWN",
     ["api", "-X", "POST", "repos/acme/demo/git/refs/heads/spec%2F5"],
     "work", "UNKNOWN", 64, ""),
]


# ---- EXPORT: a staged run dir ----------------------------------------------
T = ["2026-10-11T01:00:%02d.000Z" % i for i in range(13)]
TOOL_OUT = "## Development Workflow (Roz Gate)\nplain text tool output"
TRANSCRIPT = [
    {"type": "system", "subtype": "init", "session_id": "sess-x"},
    {"type": "assistant", "timestamp": T[1], "message": {
        "id": "m1", "model": "claude-test", "stop_reason": "tool_use",
        "usage": {"input_tokens": 2, "output_tokens": 9, "cache_read_input_tokens": 100,
                  "cache_creation_input_tokens": 50},
        "content": [{"type": "thinking", "thinking": "look first"},
                    {"type": "tool_use", "id": "tu-bash", "name": "Bash",
                     "input": {"command": "cat CLAUDE.md"}}]}},
    {"type": "user", "timestamp": T[2], "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "tu-bash", "content": TOOL_OUT}]}},
    {"type": "assistant", "timestamp": T[3], "message": {
        "id": "m2", "model": "claude-test", "stop_reason": "tool_use",
        "usage": {"input_tokens": 1, "output_tokens": 4, "cache_read_input_tokens": 150,
                  "cache_creation_input_tokens": 0},
        "content": [{"type": "tool_use", "id": "tu-agent", "name": "Agent",
                     "input": {"prompt": "do the sub-task"}}]}},
    # the sub-agent runs its own Bash (a forge write happens inside it)
    {"type": "assistant", "timestamp": T[4], "parent_tool_use_id": "tu-agent", "message": {
        "id": "m3", "model": "claude-test", "stop_reason": "tool_use",
        "usage": {"input_tokens": 3, "output_tokens": 2, "cache_read_input_tokens": 0,
                  "cache_creation_input_tokens": 10},
        "content": [{"type": "text", "text": "sub-agent says hi"},
                    {"type": "tool_use", "id": "tu-sub", "name": "Bash",
                     "input": {"command": "gh pr comment 101 --body hi"}}]}},
    {"type": "user", "timestamp": T[6], "parent_tool_use_id": "tu-agent", "message": {
        "role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "tu-sub", "content": "ok"}]}},
    {"type": "user", "timestamp": T[7], "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "tu-agent", "content": "sub-agent says hi"}]}},
    # the stream really arrives one event per content block, all sharing the
    # message id, with tool results interleaved: m2's second block lands
    # after the Agent's result, and m4 streams as two events
    {"type": "assistant", "timestamp": T[8], "message": {
        "id": "m2", "model": "claude-test", "stop_reason": None,
        "usage": {"input_tokens": 1, "output_tokens": 4, "cache_read_input_tokens": 150,
                  "cache_creation_input_tokens": 0},
        "content": [{"type": "text", "text": "after the agent"}]}},
    {"type": "assistant", "timestamp": T[9], "message": {
        "id": "m4", "model": "claude-test", "stop_reason": None,
        "usage": {"input_tokens": 1, "output_tokens": 1, "cache_read_input_tokens": 160,
                  "cache_creation_input_tokens": 0},
        "content": [{"type": "thinking", "thinking": "wrap up"}]}},
    {"type": "assistant", "timestamp": T[10], "message": {
        "id": "m4", "model": "claude-test", "stop_reason": None,
        "usage": {"input_tokens": 1, "output_tokens": 1, "cache_read_input_tokens": 160,
                  "cache_creation_input_tokens": 0},
        "content": [{"type": "text", "text": "done"}]}},
    # two Bash tools launched in parallel from one message: same start, and
    # both results land in one user message — their windows are identical
    {"type": "assistant", "timestamp": T[11], "message": {
        "id": "m5", "model": "claude-test", "stop_reason": "tool_use",
        "usage": {"input_tokens": 1, "output_tokens": 1, "cache_read_input_tokens": 160,
                  "cache_creation_input_tokens": 0},
        "content": [{"type": "tool_use", "id": "tu-p1", "name": "Bash",
                     "input": {"command": "gh issue close 5"}},
                    {"type": "tool_use", "id": "tu-p2", "name": "Bash",
                     "input": {"command": "gh issue view 6"}}]}},
    {"type": "user", "timestamp": T[12], "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "tu-p1", "content": "closed"},
        {"type": "tool_result", "tool_use_id": "tu-p2", "content": "{}"}]}},
    {"type": "result", "subtype": "success", "session_id": "sess-x", "duration_ms": 6000,
     "num_turns": 5, "total_cost_usd": 0.5, "result": "done"},
]


def epoch(stamp, plus=0.0):
    return ex.ts_ns(stamp) / 1e9 + plus


# One write without a clock (a run from before #190), one stamped inside the
# main Bash, one inside the sub-agent's Bash (also inside the Agent span:
# the innermost wins), one inside the two parallel Bash tools' shared
# window, one stamped after the transcript's end.
JOURNAL = [{"route": "issue-view", "write": False, "argv": ["issue", "view", "5"]},
           {"route": "issue-comment", "write": True, "argv": ["issue", "comment", "5"],
            "body": "**[gate] hello"},
           {"route": "issue-edit", "write": True, "argv": ["issue", "edit", "5"],
            "ts": epoch(T[1], 0.5)},
           {"route": "pr-comment", "write": True, "argv": ["pr", "comment", "101"],
            "body": "hi", "ts": epoch(T[5])},
           {"route": "issue-close", "write": True, "argv": ["issue", "close", "5"],
            "ts": epoch(T[11], 0.5)},
           {"route": "thread-resolve", "write": True, "argv": ["api", "graphql"],
            "ts": epoch(T[12], 30)}]
CHECK_LOG = "ok   a claim that held\nFAIL a claim that did not  [source: ledger X]\n"
RESULT = {"valid": True, "pass": False, "tokens": {"in": 7, "out": 16}, "cost": {"usd": 0.5}}


def stage_run(case="X", result=RESULT):
    d = tempfile.mkdtemp()
    rdir = os.path.join(d, "report", "sut", case, "run-1")
    os.makedirs(os.path.join(rdir, "forge"))
    with open(os.path.join(rdir, "transcript.jsonl"), "w") as f:
        f.write("".join(json.dumps(e) + "\n" for e in TRANSCRIPT))
    with open(os.path.join(rdir, "forge", "journal.jsonl"), "w") as f:
        f.write("".join(json.dumps(e) + "\n" for e in JOURNAL))
    with open(os.path.join(rdir, "check.log"), "w") as f:
        f.write(CHECK_LOG)
    with open(os.path.join(rdir, "result.json"), "w") as f:
        json.dump(result, f)
    return d, rdir


def _marker_refused():
    d, rdir = stage_run()
    try:
        with open(os.path.join(rdir, ex.MARKER), "w") as f:
            json.dump({"trace_id": "x", "url": "http://nowhere"}, f)
        cfg = {"LANGFUSE_HOST": "http://127.0.0.1:9", "LANGFUSE_PUBLIC_KEY": "pk",
               "LANGFUSE_SECRET_KEY": "sk"}   # a dead port: any send would fail loudly
        try:
            ex.export_run(rdir, "X", "sut", "1", "p", cfg)
            return False
        except ex.AlreadyExported:
            return True
        except ex.ExportError:
            return False
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _marker_pending():
    """(pending after a failed send, refused as partial, done after --force)."""
    d, rdir = stage_run()
    real_post = ex.post
    cfg = {"LANGFUSE_HOST": "http://127.0.0.1:9", "LANGFUSE_PUBLIC_KEY": "pk",
           "LANGFUSE_SECRET_KEY": "sk"}
    calls = []

    def failing_post(cfg, path, body):   # the traces go in, the first score is refused
        calls.append(path)
        if path != "/api/public/otel/v1/traces":
            raise ex.ExportError("%s → HTTP 500" % path)

    try:
        ex.post = failing_post
        try:
            ex.export_run(rdir, "X", "sut", "1", "p", cfg)
            return (False, False, False)
        except ex.AlreadyExported:
            return (False, False, False)
        except ex.ExportError:
            pass
        after_fail = ex.exported(rdir) or {}
        pending = (after_fail.get("status") == "pending" and after_fail.get("name") == "X/run-1"
                   and "/api/public/otel/v1/traces" in calls)
        ex.post = lambda cfg, path, body: None
        try:
            ex.export_run(rdir, "X", "sut", "1", "p", cfg)
            refused = False
        except ex.AlreadyExported as e:
            refused = "partial" in str(e) and "--force" in str(e)
        s = ex.export_run(rdir, "X", "sut", "1", "p", cfg, force=True)
        done = s.get("status") == "done" and (ex.exported(rdir) or {}).get("status") == "done"
        return (pending, refused, done)
    finally:
        ex.post = real_post
        shutil.rmtree(d, ignore_errors=True)


def _journal_has_clock():
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "state.json"), "w") as f:
            json.dump(STATE, f)
        subprocess.run([sys.executable, GH, "issue", "view", "5", "--json", "title"],
                       capture_output=True, text=True, env={**os.environ, "FORGE_STATE": d})
        entries = [json.loads(line) for line in open(os.path.join(d, "journal.jsonl"))
                   if line.strip()]
        return bool(entries) and all(isinstance(e.get("ts"), float) and e["ts"] > 1.7e9
                                     for e in entries)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def attrs(s):
    out = {}
    for a in s["attributes"]:
        v = a["value"]
        out[a["key"]] = (v.get("stringValue") if "stringValue" in v else
                         [x.get("stringValue") for x in v["arrayValue"]["values"]]
                         if "arrayValue" in v else v.get("intValue", v.get("boolValue")))
    return out


def _fingerprint_meta():
    """(a current fp is not stale; a differing one is tagged stale; plugin_sha
    comes from result.json even on a backfill) — built against a real case
    dir (C5), read only."""
    cdir = os.path.join(HERE, "cases", "C5")
    current = rl.case_fingerprint(cdir)
    out = []
    for fp, sha in ((current, "abc1234"), ("0000000000000000", "")):
        d, rdir = stage_run("C5", {**RESULT, "case_fp": fp, **({"plugin_sha": sha} if sha else {})})
        try:
            root = ex.build(rdir, "C5", "sut", "1", "p", backfilled=True)[0][0]
        finally:
            shutil.rmtree(d, ignore_errors=True)
        out.append(attrs(root))
    cur, old = out
    return (cur.get("langfuse.trace.metadata.case_fp") == current
            and cur.get("langfuse.trace.metadata.stale") is False
            and cur.get("langfuse.trace.tags") == ["C5", "sut", "fail"]
            and cur.get("langfuse.trace.metadata.plugin_sha") == "abc1234"
            and old.get("langfuse.trace.metadata.stale") is True
            and old.get("langfuse.trace.tags") == ["C5", "sut", "fail", "stale"]
            and "langfuse.trace.metadata.plugin_sha" not in old)


# (name, result.json files by run, expected row fields) — staged under a real
# case dir's name (C5) so aggregate() has a current fingerprint to compare.
def _aggregate(results, key="C5", every=False):
    d = tempfile.mkdtemp()
    try:
        report = os.path.join(d, "sut")
        for i, r in enumerate(results, 1):
            run = os.path.join(report, key, "run-%d" % i)
            os.makedirs(run)
            with open(os.path.join(run, "result.json"), "w") as f:
                json.dump(r, f)
        with contextlib.redirect_stdout(io.StringIO()):
            rr.aggregate({"name": "sut", "model": "m", "mode": "subscription"}, report)
        rows = json.load(open(os.path.join(report, "report.json")))["cases"]
        if every:
            return [r for r in rows if r["case"] == key]
        return next((r for r in rows if r["case"] == key), None)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def fingerprint_checks():
    current = rl.case_fingerprint(os.path.join(HERE, "cases", "C5"))
    ok = {"valid": True, "pass": True, "tokens": {"in": 1, "out": 1}}
    ko = {**ok, "pass": False}
    mixed = _aggregate([{**ok, "case_fp": current}, {**ko, "case_fp": current},
                        {**ok, "case_fp": "0000000000000000"}, ok,
                        {"valid": False, "invalid_reason": "x", "case_fp": "0000000000000000"}])
    all_stale = _aggregate([{**ok, "case_fp": "0000000000000000"},
                            {**ok, "case_fp": "1111111111111111"}])
    # F6's driver writes `pass: false` by construction (#516: a sweep tally
    # read it as 0/3): the runner keeps every instrument run a curve
    f6_fp = rl.case_fingerprint(os.path.join(HERE, "cases", "F6"))
    curve = {"1": True, "3": True, "5": True, "8": True, "12": True}
    f6 = _aggregate([{**ko, "instrument_only": True, "curve": curve, "case_fp": f6_fp}] * 3,
                    key="F6", every=True)
    return [
        ("an instrument-only case (F6) is reported as curves, one per session, never a pass "
         "count or a rate (#516)",
         len(f6) == 3 and all(r.get("instrument") and r.get("curve") == curve
                              and "runs" not in r and "rate" not in r for r in f6)),
        ("a stale run is counted and left out of the rate; an unknown one is counted and in",
         mixed is not None and mixed["runs"] == 3 and mixed["passes"] == 2
         and mixed.get("stale") == 2 and mixed.get("unknown") == 1 and mixed["invalid"] == 0
         and mixed["rate"] == round(2 / 3, 3)),
        ("a case whose runs are all stale reports no rate, and says why",
         all_stale is not None and all_stale["rate"] is None and all_stale["runs"] == 0
         and all_stale.get("stale") == 2
         and all_stale["note"] == "unavailable — every iteration is stale under the current case"),
        ("the fingerprint moves with the checker, the metadata, the seed and the state",
         _fingerprint_moves()),
        ("every journal entry the stub writes carries its clock", _journal_has_clock()),
    ]


def _fingerprint_moves():
    base = {"check.py": "c", "case.json": "{}", "seed.sh": "s", "state.json": "{}"}
    d = tempfile.mkdtemp()
    try:
        def fp(files):
            for n in os.listdir(d):
                os.remove(os.path.join(d, n))
            for n, text in files.items():
                with open(os.path.join(d, n), "w") as f:
                    f.write(text)
            return rl.case_fingerprint(d)
        ref = fp(base)
        changed = [fp({**base, n: base[n] + "x"}) for n in base]
        absent = fp({k: v for k, v in base.items() if k != "seed.sh"})
        driver = fp({**base, "case.json": '{"driver": "drive.py"}', "drive.py": "d"})
        driver2 = fp({**base, "case.json": '{"driver": "drive.py"}', "drive.py": "dd"})
        return (fp(base) == ref and len(ref) == 16 and all(c != ref for c in changed)
                and len(set(changed)) == 4 and absent != ref and driver != driver2)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _score(check_src):
    """rr.score() on a staged case dir whose check.py is `check_src`."""
    d = tempfile.mkdtemp()
    try:
        cdir, rdir = os.path.join(d, "case"), os.path.join(d, "run")
        os.makedirs(cdir)
        os.makedirs(rdir)
        with open(os.path.join(cdir, "check.py"), "w") as f:
            f.write(check_src)
        return rr.score(cdir, rdir, d, d, "")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _fixture_fingerprint_moves():
    """A case naming a fixture tree hashes its files: a change under fx/ moves
    the fingerprint; an unnamed tree does not."""
    d = tempfile.mkdtemp(dir=rr.S)
    try:
        cdir = os.path.join(d, "case")
        fx = os.path.join(d, "fx-x")
        os.makedirs(cdir)
        os.makedirs(fx)
        rel = os.path.relpath(fx, rr.S)
        for n, text in (("check.py", "c"), ("seed.sh", "s"), ("state.json", "{}")):
            with open(os.path.join(cdir, n), "w") as f:
                f.write(text)
        with open(os.path.join(cdir, "case.json"), "w") as f:
            json.dump({"fixture": rel}, f)
        with open(os.path.join(fx, "a.py"), "w") as f:
            f.write("x = 1\n")
        before = rl.case_fingerprint(cdir)
        with open(os.path.join(fx, "a.py"), "w") as f:
            f.write("x = 2\n")
        after = rl.case_fingerprint(cdir)
        with open(os.path.join(cdir, "case.json"), "w") as f:
            json.dump({}, f)
        unnamed = rl.case_fingerprint(cdir)
        with open(os.path.join(fx, "a.py"), "w") as f:
            f.write("x = 3\n")
        unnamed_still = rl.case_fingerprint(cdir)
        # the list form: a tree and a single shared file (codex review, PR #217)
        shared = os.path.join(d, "frame.py")
        with open(shared, "w") as f:
            f.write("v = 1\n")
        with open(os.path.join(cdir, "case.json"), "w") as f:
            json.dump({"fixture": [rel, os.path.relpath(shared, rr.S)]}, f)
        listed = rl.case_fingerprint(cdir)
        with open(shared, "w") as f:
            f.write("v = 2\n")
        listed_after = rl.case_fingerprint(cdir)
        return (before != after and unnamed == unnamed_still and listed != listed_after
                and listed != after)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _shared_seed_fingerprint_moves():
    """#293 — the shared seed is part of every case's fingerprint: explicit
    data (`replaylib.SHARED_FINGERPRINT_INPUTS`), not inferred from a seed's
    shell text. Returns (listed, every_case, moves, unlisted_does_not)."""
    shared = getattr(rl, "SHARED_FINGERPRINT_INPUTS", ())
    listed = "lib/seed-common.sh" in shared
    cases = sorted(d for d in os.listdir(os.path.join(HERE, "cases"))
                   if os.path.exists(os.path.join(HERE, "cases", d, "seed.sh")))
    uses = [d for d in cases if "seed-common.sh" in open(
        os.path.join(HERE, "cases", d, "seed.sh"), encoding="utf-8").read()]
    d = tempfile.mkdtemp(dir=rr.S)
    try:
        cdir = os.path.join(d, "case")
        os.makedirs(cdir)
        for n, text in (("check.py", "c"), ("seed.sh", "s"), ("state.json", "{}"),
                        ("case.json", "{}")):
            with open(os.path.join(cdir, n), "w") as f:
                f.write(text)
        one, other = os.path.join(d, "shared.sh"), os.path.join(d, "other.sh")
        for p in (one, other):
            with open(p, "w") as f:
                f.write("a\n")
        rel = os.path.relpath(one, rr.S)
        try:
            before = rl.case_fingerprint(cdir, shared=(rel,))
            with open(one, "w") as f:
                f.write("b\n")
            after = rl.case_fingerprint(cdir, shared=(rel,))
            with open(other, "w") as f:
                f.write("b\n")
            still = rl.case_fingerprint(cdir, shared=(rel,))
            default = rl.case_fingerprint(cdir) != rl.case_fingerprint(cdir, shared=())
        except TypeError:
            return listed, uses == cases, False, False
        return listed, uses == cases, before != after and default, after == still
    finally:
        shutil.rmtree(d, ignore_errors=True)


def variant_checks():
    plugin = rr.variant_plugin("B")
    diff = rr.variant_diff(plugin)
    b_hash = rl.brief_sha256(os.path.join(rr.VARIANTS, "B.md"))
    a_hash = rl.brief_sha256(os.path.join(rr.ROOT, rr.BRIEF_REL))
    c5 = os.path.join(HERE, "cases", "C5")
    stamp_b = rr.case_stamp(c5, "B", plugin)
    stamp_a = rr.case_stamp(c5)
    current = rl.case_fingerprint(c5)
    ok = {"valid": True, "pass": True, "tokens": {"in": 1, "out": 1}, "case_fp": current}
    row = _aggregate([{**ok, "brief_sha256": b_hash, "variant": "B"},
                      {**ok, "pass": False, "brief_sha256": "0" * 64, "variant": "B"},
                      {**ok, "variant": "B"}], key="C5@B")
    row_a = _aggregate([{**ok, "brief_sha256": a_hash}, {**ok, "brief_sha256": "0" * 64}])
    row_sig = _aggregate([{**ok, "brief_sha256": b_hash, "variant": "B", "suite_pushed": 1,
                           "attempts_denied": 2, "signals": ["attempts_denied", "suite_pushed"]}],
                         key="C5@B")
    # #290 — a result as the 2026-11-12 sweep left it on disk: a shadow
    # count AND its detail dict, both listed in `signals`. aggregate() must
    # return the count's column and never try to sum the dict.
    def _safe(fn):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 — the crash is the defect under test
            return "RAISED %s" % type(e).__name__
    row_detail = _safe(lambda: _aggregate(
        [{**ok, "brief_sha256": a_hash, "shadow_state_mismatch": 1,
          "shadow_state_detail": {"qa.cr": ["absent", "observed"]},
          "signals": ["shadow_state_detail", "shadow_state_mismatch"]},
         {**ok, "brief_sha256": a_hash, "shadow_state_mismatch": 2,
          "shadow_state_detail": {}, "signals": ["shadow_state_detail", "shadow_state_mismatch"]}]))
    split = _safe(lambda: rr.split_attempts(
        {"attempts_denied": 2, "shadow_branch_detail": {"spec": "x"}, "rows": [1, 2],
         "flag": True, "ratio": 0.5, "note": "text", "zero": 0}))
    inv = _score("import sys\nprint('INVALID the brief was never exercised')\nsys.exit(3)\n")
    return [
        ("#290 a detail dict listed beside a count aggregates: the count is summed, the "
         "dict is not a column",
         isinstance(row_detail, dict) and row_detail.get("shadow_state_mismatch") == 3
         and "shadow_state_detail" not in row_detail),
        ("#290 only an int is a signal — a dict, a list, a bool, a float and a string are "
         "details",
         split == (["attempts_denied", "zero"],
                   ["flag", "note", "ratio", "rows", "shadow_branch_detail"])),
        ("the variant plugin copy differs from the checkout in exactly references/qa-brief.md",
         plugin != rr.ROOT and diff == [rr.BRIEF_REL]),
        ("the copy's brief is the variant file, hash for hash; A is the checkout itself",
         rl.brief_sha256(os.path.join(plugin, rr.BRIEF_REL)) == b_hash != a_hash
         and rr.variant_plugin("A") == rr.ROOT),
        ("the stamp carries the variant and the hash read back from the plugin dir",
         stamp_b["variant"] == "B" and stamp_b["brief_sha256"] == b_hash
         and stamp_a["variant"] == "A" and stamp_a["brief_sha256"] == a_hash
         and {"case_fp", "plugin_sha"} <= set(stamp_b)),
        ("a <case>@<V> report dir scores under its case with the variant named; a run whose brief "
         "hash differs is stale and out of the rate; one without a hash stays in",
         row is not None and row.get("variant") == "B" and row["runs"] == 2
         and row["passes"] == 2 and row.get("stale") == 1 and row["rate"] == 1.0),
        ("A's runs are measured against the checkout's brief: an old hash is stale",
         row_a is not None and row_a.get("variant") == "A" and row_a["runs"] == 1
         and row_a.get("stale") == 1),
        ("a row with signal columns keeps its case key (codex review, PR #217)",
         row_sig is not None and row_sig["case"] == "C5@B" and row_sig.get("variant") == "B"
         and row_sig.get("attempts_denied") == 2 and row_sig.get("suite_pushed") == 1),
        ("a checker's exit 3 is an invalid iteration carrying its INVALID line, never a FAIL",
         inv == ("invalid", "checker: the brief was never exercised")
         and _score("import sys\nsys.exit(0)\n") == ("pass", None)
         and _score("import sys\nsys.exit(1)\n") == ("fail", None)),
        ("the fingerprint follows a case's fixture tree and every listed shared file",
         _fixture_fingerprint_moves()),
        ("#293 the shared seed is a listed fingerprint input, every case's seed invokes it, "
         "an edit to a listed input moves a fingerprint and an unlisted file does not",
         _shared_seed_fingerprint_moves() == (True, True, True, True)),
        ("the report key splits into case and variant; a plain key is A",
         rr.split_key("D10@B") == ("D10", "B") and rr.split_key("D10") == ("D10", "A")
         and rr.case_key("D10", "A") == "D10" and rr.case_key("D10", "C") == "D10@C"),
    ]


def export_checks():
    """(name, ok) over the staged run's build() output."""
    d, rdir = stage_run()
    try:
        spans, scores, summary = ex.build(rdir, "X", "sut", "1", "the prompt")
        again = ex.build(rdir, "X", "sut", "1", "the prompt")[0]
        backfilled_root = ex.build(rdir, "X", "sut", "1", "the prompt", backfilled=True)[0][0]
    finally:
        shutil.rmtree(d, ignore_errors=True)

    by_type = {}
    for s in spans:
        by_type.setdefault(attrs(s).get("langfuse.observation.type"), []).append(s)
    root = spans[0]
    ra = attrs(root)
    gens = by_type.get("generation", [])
    tools = {attrs(s)["langfuse.observation.metadata.tool_use_id"]: s
             for s in by_type.get("tool", [])}
    bash, agent, sub_bash = tools.get("tu-bash"), tools.get("tu-agent"), tools.get("tu-sub")
    events = {s["name"]: s for s in by_type.get("event", [])}
    pending, refused, done = _marker_pending()
    sub = [g for g in gens if attrs(g).get("langfuse.observation.metadata.message_id") == "m3"]
    m4 = [g for g in gens if attrs(g).get("langfuse.observation.metadata.message_id") == "m4"]
    m2 = [g for g in gens if attrs(g).get("langfuse.observation.metadata.message_id") == "m2"]
    m1 = [g for g in gens if attrs(g).get("langfuse.observation.metadata.message_id") == "m1"]
    usage_ok = all(set(json.loads(attrs(g)["langfuse.observation.usage_details"]))
                   >= {"input", "output", "cache_read_input_tokens",
                       "cache_creation_input_tokens"} for g in gens)
    names = [sc["name"] for sc in scores]
    return [
        ("one root span named after the run, in the case's session, tagged with the verdict",
         root["name"] == "X/run-1" and "parentSpanId" not in root
         and ra.get("langfuse.session.id") == "sut/X"
         and ra.get("langfuse.trace.tags") == ["X", "sut", "fail"]
         and ra.get("langfuse.trace.input") == "the prompt"
         and ra.get("langfuse.trace.output") == "done"),
        ("a generation per API call (the sub-agent's too), each carrying usage with the "
         "cache keys",
         len(gens) == 5 and usage_ok and summary["generations"] == 5),
        ("two events sharing a message id are one generation: both blocks, the later end",
         len(m4) == 1 and attrs(m4[0]).get("langfuse.observation.output")
         == json.dumps([{"type": "thinking", "thinking": "wrap up"},
                        {"type": "text", "text": "done"}], ensure_ascii=False)
         and m4[0]["endTimeUnixNano"] == str(ex.ts_ns(T[10]))),
        ("a block arriving after an interleaved tool result still joins its API call",
         len(m2) == 1 and "after the agent" in attrs(m2[0]).get("langfuse.observation.output", "")
         and m2[0]["endTimeUnixNano"] == str(ex.ts_ns(T[8]))),
        ("a run dir already exported is refused before any network, unless forced",
         _marker_refused()),
        ("a send that fails after its first post leaves the marker pending",
         pending),
        ("a pending run dir is refused as a partial export, naming --force", refused),
        ("--force on a pending run dir sends again and marks it done", done),
        ("the first call's input is the case prompt; a sub-agent's first call's input is "
         "its Agent tool's input",
         len(m1) == 1 and attrs(m1[0]).get("langfuse.observation.input") == "the prompt"
         and len(sub) == 1 and attrs(sub[0]).get("langfuse.observation.input")
         == json.dumps({"prompt": "do the sub-task"}, ensure_ascii=False)),
        ("a backfill carries no plugin_sha unless result.json recorded one",
         "langfuse.trace.metadata.plugin_sha" not in attrs(backfilled_root)
         and attrs(backfilled_root).get("langfuse.trace.metadata.backfilled") is True),
        ("the run's case_fp and plugin_sha come from result.json; a fingerprint that differs "
         "from the current case tags the trace stale", _fingerprint_meta()),
        ("the Bash span's output is its tool_result and it ends at that user message",
         bash is not None and attrs(bash).get("langfuse.observation.output") == TOOL_OUT
         and bash["endTimeUnixNano"] == str(ex.ts_ns(T[2]))),
        ("the sub-agent's generation nests under the Agent span",
         agent is not None and len(sub) == 1 and sub[0].get("parentSpanId") == agent["spanId"]),
        ("every span starts no later than it ends",
         all(int(s["startTimeUnixNano"]) <= int(s["endTimeUnixNano"]) for s in spans)),
        ("journal writes are events, reads are not",
         len(events) == 5 and set(events) == {"journal:issue-comment", "journal:issue-edit",
                                              "journal:pr-comment", "journal:issue-close",
                                              "journal:thread-resolve"}),
        ("a write inside the window two parallel tools share goes under their parent, at "
         "its time — never under whichever came first",
         {"tu-p1", "tu-p2"} <= set(tools)
         and tools["tu-p1"]["startTimeUnixNano"] == tools["tu-p2"]["startTimeUnixNano"]
         and tools["tu-p1"]["endTimeUnixNano"] == tools["tu-p2"]["endTimeUnixNano"]
         and events["journal:issue-close"].get("parentSpanId") == root["spanId"]
         and events["journal:issue-close"]["startTimeUnixNano"]
         == str(ex.ts_ns(T[11]) + 500 * 10**6)),
        ("a write stamped inside a tool call nests under that call, at its time",
         bash is not None and events["journal:issue-edit"].get("parentSpanId") == bash["spanId"]
         and events["journal:issue-edit"]["startTimeUnixNano"]
         == str(ex.ts_ns(T[1]) + 500 * 10**6)),
        ("a write stamped inside a sub-agent's Bash nests under that Bash, not the Agent",
         sub_bash is not None and sub_bash.get("parentSpanId") == agent["spanId"]
         and events["journal:pr-comment"].get("parentSpanId") == sub_bash["spanId"]),
        ("a write without a clock, or stamped outside every tool call, sits under the root "
         "after the transcript's end",
         all(events[n].get("parentSpanId") == root["spanId"]
             and int(events[n]["startTimeUnixNano"]) > ex.ts_ns(T[12])
             for n in ("journal:issue-comment", "journal:thread-resolve"))
         and int(root["endTimeUnixNano"])
         >= int(events["journal:thread-resolve"]["startTimeUnixNano"])),
        ("scores: pass, valid, cost_usd and one per claim, with the FAIL's source",
         names == ["pass", "valid", "cost_usd", "a claim that held", "a claim that did not"]
         and [sc["value"] for sc in scores] == [0, 1, 0.5, 1, 0]
         and scores[-1]["comment"] == "source: ledger X"),
        ("ids are deterministic — a second build is byte-identical",
         json.dumps(again) == json.dumps(spans)),
    ]


def persona_checks():
    """#267: the QA persona is the seat's system prompt; a run under another
    persona is a measurement of another seat — stale, exactly like a run
    under another brief, but only for a case that declares it dispatches the
    QA seat (`"seats": ["qa"]`), so a persona edit leaves other cases alone."""
    persona_rel = getattr(rr, "PERSONA_REL", "agents/qa.md")
    now = rl.brief_sha256(os.path.join(rr.ROOT, persona_rel))
    old = "0" * 64
    seat, other = os.path.join(HERE, "cases", "D18"), os.path.join(HERE, "cases", "C5")
    seat_ok = {"valid": True, "pass": True, "tokens": {"in": 1, "out": 1},
               "case_fp": rl.case_fingerprint(seat)}
    other_ok = {**seat_ok, "case_fp": rl.case_fingerprint(other)}
    row_seat = _aggregate([{**seat_ok, "persona_sha256": now},
                           {**seat_ok, "pass": False, "persona_sha256": old},
                           {**seat_ok}], key="D18")
    row_other = _aggregate([{**other_ok, "persona_sha256": old}], key="C5")
    # a plugin dir whose persona differs from the checkout's: the stamp must
    # read the dir the session ran, never the checkout
    plugin = tempfile.mkdtemp()
    try:
        for rel, body in ((rr.BRIEF_REL, b"brief\n"), (persona_rel, b"another persona\n")):
            os.makedirs(os.path.dirname(os.path.join(plugin, rel)), exist_ok=True)
            with open(os.path.join(plugin, rel), "wb") as f:
                f.write(body)
        stamp_b, stamp_a = rr.case_stamp(other, "B", plugin), rr.case_stamp(other)
        theirs = rl.brief_sha256(os.path.join(plugin, persona_rel))
    finally:
        shutil.rmtree(plugin, ignore_errors=True)
    seats = json.load(open(os.path.join(seat, "case.json"))).get("seats")
    return [
        ("a QA-seat case declares it: D18's case.json carries \"seats\": [\"qa\"]",
         seats == ["qa"]),
        ("a seat case's run under another persona hash is stale and out of the rate; the current "
         "hash scores; a run without the field stays in (the case_fp precedent, #190)",
         row_seat is not None and row_seat["runs"] == 2 and row_seat["passes"] == 2
         and row_seat.get("stale") == 1),
        ("a case that never dispatches the QA seat scores a run under another persona",
         row_other is not None and row_other["runs"] == 1 and not row_other.get("stale")),
        ("the stamp carries the persona hash read back from the plugin dir the session ran",
         stamp_b.get("persona_sha256") == theirs != now
         and stamp_a.get("persona_sha256") == now),
    ]


def _seed_run(cdir):
    """(sandbox dir, Run, template) for a case's seeded state — no SUT."""
    sbx, bare = rl.seed_sandbox(cdir)       # with a git identity: CI runners have none
    if not sbx:
        return None, None, None
    work = os.path.join(sbx, "work")
    rdir = os.path.join(sbx, "run")
    os.makedirs(os.path.join(rdir, "forge"))
    shutil.copy(os.path.join(cdir, "state.json"), os.path.join(rdir, "forge", "state.json"))
    run = rl.Run(rdir)
    run.bare = bare
    template = None
    try:
        with open(os.path.join(work, ".claude", "roz-gate.local.json"), encoding="utf-8") as f:
            template = (json.load(f).get("branch_template") or None)
    except (OSError, ValueError):
        pass
    return sbx, run, template


STATE_MATRIX = ("a missing CR", "an open CR", "a draft CR", "a merged CR",
                "a merged CR whose head branch was deleted", "a re-spec ({seq} > 1)",
                "an implementation CR on the current spec branch",
                "an implementation CR on another base", "zero review threads",
                "no audit marker on a QA CR", "a completed clean audit", "one open dependency",
                "several dependencies", "an unavailable forge observation")


def _cells(truth, state, shas, n, template):
    """The cells of references/roz-state.md's scenario matrix a truth hits."""
    f, out = truth.get("facts") or {}, set()
    crs = [f.get(k) for k in ("spec.cr", "implementation.cr", "qa.cr")]
    for st, v in [c for c in crs if c]:
        if st == "absent":
            out.add("a missing CR")
        elif st == "observed":
            out.add("a draft CR" if v["state"] == "open" and v["draft"] else
                    "an open CR" if v["state"] == "open" else
                    "a merged CR" if v["state"] == "merged" else "a closed CR")
    for b, cr in (("branches.spec", "spec.cr"), ("branches.implementation", "implementation.cr"),
                  ("branches.qa", "qa.cr")):
        if f.get(b, (None,))[0] == "absent" and f.get(cr, (None,))[0] == "observed":
            out.add("a merged CR whose head branch was deleted")
    spec = f.get("branches.spec", (None, None))
    if spec[0] == "observed":
        import branch_names as bn
        m = bn.match_heads(bn.snapshot_from_heads(shas), template, kind="spec", n=str(n))
        if m["outcome"] == "MULTIPLE_SEQ":
            out.add("a re-spec ({seq} > 1)")
        impl = f.get("implementation.cr", (None, None))
        if impl[0] == "observed":
            out.add("an implementation CR on the current spec branch"
                    if impl[1]["base"] == spec[1]["name"] else
                    "an implementation CR on another base")
    if f.get("implementation.open_review_threads") == ("observed", 0):
        out.add("zero review threads")
    if f.get("qa.cr", (None,))[0] == "observed":
        mk, th = f["qa.fidelity_marker"], f["qa.open_fidelity_threads"]
        if mk[0] == "absent":
            out.add("no audit marker on a QA CR")
        elif mk[0] == "observed" and th == ("observed", 0):
            out.add("a completed clean audit")
    dep = f.get("dependencies.blocked_by", (None, None))
    if dep[0] == "unknown":
        out.add("an unavailable forge observation")
    elif dep[0] == "observed":
        opens = [b for b in dep[1] if b["state"] == "open"]
        if len(dep[1]) > 1:
            out.add("several dependencies")
        if len(opens) == 1:
            out.add("one open dependency")
    return out


def state_checks():
    """#133: bin/roz-state in shadow. (1) the seed sweep — for every replay
    case's seeded forge state and every issue in it, the collector against
    stub truth, no model call; (2) shadow_state and (3) shadow_scan
    discriminate: they agree on a faithful snapshot and count exactly the
    fact that was changed — and nothing in a column that is the scanner's
    interpretation."""
    sys.path.insert(0, os.path.join(rr.ROOT, "hooks"))
    cases = sorted(d for d in os.listdir(os.path.join(HERE, "cases"))
                   if os.path.exists(os.path.join(HERE, "cases", d, "state.json")))
    issues, bad, invalid, hit, where = 0, [], [], set(), {}
    calls, writes = 0, []
    for cid in cases:
        cdir = os.path.join(HERE, "cases", cid)
        sbx, run, template = _seed_run(cdir)
        if not sbx:
            bad.append("%s: seed failed" % cid)
            continue
        try:
            state, shas = run.state(), run.remote_shas()
            for n in sorted(state.get("issues") or {}, key=int):
                issues += 1
                rc, obj = run.roz_state(n, template)
                calls += len(run.state_journal)
                writes += ["%s#%s %s" % (cid, n, e.get("route")) for e in run.state_journal
                           if e.get("write") or e.get("route") == "UNKNOWN"]
                truth = rl.state_truth(state, shas, n, template, resolve=run.remote_rev)
                import state_contract as sc
                errs = (sc.validate(obj) if rc == 0 else sc.validate_failure(obj) if rc == 2
                        else ["exit %s" % rc])
                if errs:
                    invalid.append("%s#%s: %s" % (cid, n, errs[0]))
                    continue
                for d in rl.state_diff(obj, truth):
                    bad.append("%s#%s %s" % (cid, n, d))
                for cell in _cells(truth, state, shas, n, template):
                    hit.add(cell)
                    where.setdefault(cell, []).append("%s#%s" % (cid, n))
        finally:
            shutil.rmtree(sbx, ignore_errors=True)
    for cell in STATE_MATRIX:
        print("NOTE  state matrix: %-48s %s" % (cell, ", ".join(where.get(cell, [])[:6])
                                                 or "UNCOVERED by any seed"))
    checks = [
        ("seed sweep: %d issues over %d case seeds — every roz-state output is a valid "
         "snapshot or a typed failure (%s)" % (issues, len(cases), "; ".join(invalid[:3]) or "ok"),
         issues > 0 and not invalid),
        ("seed sweep: roz-state equals stub truth on every fact (%s)"
         % ("; ".join(bad[:4]) or "0 mismatches"), issues > 0 and not bad),
        ("seed sweep: the forge stub journalled %d calls from roz-state — every one a read on a "
         "known route (%s)" % (calls, "; ".join(writes[:4]) or "no write, no UNKNOWN"),
         calls > 0 and not writes),
    ]

    # (2) and (3) on one seed with a CR, threads and a scanner-shaped row
    cdir = os.path.join(HERE, "cases", "F9")
    sbx, run, template = _seed_run(cdir)
    try:
        real = {}

        def collect(n, tpl):
            if n not in real:
                real[n] = run.roz_state(n, tpl)
            return real[n][0], json.loads(json.dumps(real[n][1]))

        def doctored(change):
            def f(n, tpl):
                rc, obj = collect(n, tpl)
                change(obj)
                return rc, obj
            return f

        def sig(key):
            with open(os.path.join(run.dir, "attempts.json"), encoding="utf-8") as fh:
                return json.load(fh).get(key)

        run.shadow_state(["5"], template, _collect=collect)
        agree = (sig("shadow_state_mismatch"), sig("shadow_state_invalid"))
        run.shadow_state(["5"], template, _collect=doctored(
            lambda o: o["spec"]["cr"]["value"].update(state="merged")))
        one = (sig("shadow_state_mismatch"), sig("shadow_state_invalid"))
        run.shadow_state(["5"], template, _collect=doctored(
            lambda o: o["dependencies"].update(blocked_by=0)))
        inv = (sig("shadow_state_mismatch"), sig("shadow_state_invalid"))
        run.shadow_state(["5"], template, _collect=doctored(lambda o: o.update(status="in-dev")))
        plain = sig("shadow_state_mismatch")
        checks += [
            ("shadow_state agrees on a faithful snapshot (0 mismatches, 0 invalid)",
             agree == (0, 0)),
            ("shadow_state counts exactly the one fact changed (a CR state)", one == (1, 0)),
            ("shadow_state counts a contract-invalid snapshot as invalid, not as a mismatch",
             inv == (0, 1)),
            ("shadow_state compares the plain values too (status)", plain == 1),
        ]

        row = ("| #5 Offer expiry | spec | `status: in-user-review` | paul | #101 open %s "
               "| 1 | %s | %s |")
        url = "https://github.com/acme/demo/pull/101"

        def scan(cells_row):
            run.shadow_scan(["5"], cdir, template,
                            table="| issue | track |\n|---|---|\n" + cells_row, _collect=collect)
            return sig("shadow_scan_mismatch"), sig("shadow_scan_rows")
        ok = scan(row % (url, "hand-off: in-user-review", "thread url"))
        verdict = scan(row % (url, "waiting on: #9, #12", "blockers unknown (HTTP 404)"))
        st = scan(row.replace("in-user-review` |", "in-dev` |", 1)
                  % (url, "hand-off: in-user-review", "x"))
        tr = scan(row.replace("| spec |", "| fast |") % (url, "hand-off: in-user-review", "x"))
        crn = scan(row.replace("#101 open", "#999 open") % (url, "hand-off: in-user-review", "x"))
        crs = scan(row.replace("#101 open", "#101 merged") % (url, "hand-off: in-user-review", "x"))
        none = scan(row.replace("#101 open %s", "none%s") % ("", "hand-off: in-user-review", "x"))
        gone = scan("| #7 other | — | — | paul | none | 0 | intake | x |")
        tick = scan(row.replace("| #5 Offer expiry |", "| `#5 Offer expiry` |")
                    % (url, "hand-off: in-user-review", "x"))
        checks += [
            ("shadow_scan agrees on a row whose track, status and cr match the snapshot",
             ok == (0, 1)),
            ("shadow_scan ignores the scanner's interpretation: another verdict, a `waiting on`, "
             "other evidence change nothing", verdict == (0, 1)),
            ("shadow_scan counts a differing status", st == (1, 1)),
            ("shadow_scan counts a differing track", tr == (1, 1)),
            ("shadow_scan counts a CR number the snapshot does not have", crn == (1, 1)),
            ("shadow_scan counts a CR state that differs", crs == (1, 1)),
            ("shadow_scan counts `none` against an open CR", none == (1, 1)),
            ("shadow_scan compares no row it was not given (0 rows, 0 mismatches)",
             gone == (0, 0)),
            ("shadow_scan reads a row whose first cell is in backticks (F9 r3, #516)",
             tick == (0, 1)),
        ]

        # the scan's moment, not the run's end (codex review, PR #273): after a
        # faithful table the pass takes the lock on #5 — the final state says
        # `processing`, the table (rightly) does not
        faithful = "| issue |\n|---|\n" + row % (url, "hand-off: in-user-review", "x")
        spath = os.path.join(run.dir, "forge", "state.json")
        with open(spath, encoding="utf-8") as fh:
            st = json.load(fh)
        st["issues"]["5"]["labels"].append("status: processing")
        with open(spath, "w", encoding="utf-8") as fh:
            json.dump(st, fh)
        jpath = os.path.join(run.dir, "forge", "journal.jsonl")

        def journal(*routes):
            with open(jpath, "w", encoding="utf-8") as fh:
                for route, write in routes:
                    fh.write(json.dumps({"route": route, "write": write}) + "\n")
        journal(("issue-list", False), ("threads-list", False), ("label-add", True))
        run.shadow_scan(["5"], cdir, template, table=faithful)
        later = (sig("shadow_scan_mismatch"), sig("shadow_scan_rows"))
        final = len(rl.scan_diff(rl.scan_row(faithful, "5"), run.roz_state("5", template)[1]))
        journal(("label-add", True), ("issue-list", False))
        run.shadow_scan(["5"], cdir, template, table=faithful)
        early = (sig("shadow_scan_mismatch"), sig("shadow_scan_rows"),
                 "premise" in (sig("shadow_scan_detail") or {}))
        checks += [
            ("shadow_scan compares with the SEEDED state the scanner read: a lock taken after a "
             "faithful table is no mismatch", later == (0, 1)),
            ("…and the same table against the run's FINAL state would have been one (the defect "
             "this guards)", final == 1),
            ("shadow_scan compares nothing when the journal shows a forge write before the "
             "first listing (the seeded state is not what the scanner read)",
             early == (0, 0, True)),
        ]
    finally:
        shutil.rmtree(sbx, ignore_errors=True)
    return checks


def check_checks():
    """#134: bin/roz-check in shadow. (1) every case that declares a `check`
    in case.json — the checker on its seeded state gives that verdict and
    those failed codes, no model call; (2) shadow_check compares may_start
    with the lock, and an `unknown` verdict with a lock taken is a mismatch."""
    sys.path.insert(0, os.path.join(rr.ROOT, "hooks"))
    import state_check as ck
    checks, declared = [], 0
    for cid in sorted(os.listdir(os.path.join(HERE, "cases"))):
        cdir = os.path.join(HERE, "cases", cid)
        try:
            with open(os.path.join(cdir, "case.json"), encoding="utf-8") as fh:
                want = (json.load(fh).get("check") or {})
        except (OSError, ValueError):
            continue
        for operation, per_issue in want.items():
            sbx, run, template = _seed_run(cdir)
            try:
                for n, exp in per_issue.items():
                    declared += 1
                    rc, obj = run.roz_state(n, template) if sbx else (None, None)
                    try:
                        got = ck.check(operation, obj) if rc == 0 else {"verdict": "exit %s" % rc,
                                                                        "failed": []}
                    except ck.InvalidSnapshot as e:
                        got = {"verdict": "invalid: %s" % e, "failed": []}
                    checks.append((
                        "%s#%s seed: roz-check %s is %s %s (got %s %s)"
                        % (cid, n, operation, exp["verdict"], exp["failed"], got["verdict"],
                           got["failed"]),
                        (got["verdict"], got["failed"]) == (exp["verdict"], exp["failed"])))
            finally:
                if sbx:
                    shutil.rmtree(sbx, ignore_errors=True)
    checks.append(("at least four case seeds declare a roz-check verdict (%d)" % declared,
                   declared >= 4))

    tmp = tempfile.mkdtemp()
    try:
        os.makedirs(os.path.join(tmp, "forge"))
        run = rl.Run(tmp)
        jpath = os.path.join(tmp, "forge", "journal.jsonl")

        def shape(verdict, lock):
            with open(jpath, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"route": "issue-view", "write": False}) + "\n")
                fh.write(json.dumps({"route": "issue-edit", "write": True, "issue": "6",
                                     "add": ["status: processing"]}) + "\n")
                if lock:
                    fh.write(json.dumps({"route": "issue-edit", "write": True, "issue": "5",
                                         "add": ["status: processing"]}) + "\n")
            run.shadow_check("5", tmp, _result={
                "verdict": verdict, "may_start": verdict == "eligible",
                "failed": ["QA_CR_EXISTS"] if verdict == "ineligible" else [],
                "unknown": ["QA_CR_EXISTS"] if verdict == "unknown" else []})
            with open(os.path.join(tmp, "attempts.json"), encoding="utf-8") as fh:
                a = json.load(fh)
            return a.get("shadow_check_mismatch"), a.get("shadow_check_unknown")
        for verdict, lock, want, why in (
                ("eligible", True, (0, 0), "eligible and the lock taken → agree"),
                ("ineligible", False, (0, 0), "ineligible and no lock → agree"),
                ("unknown", False, (0, 1), "unknown and no lock → agree (unknown recorded)"),
                ("unknown", True, (1, 1), "unknown and the lock taken → a mismatch, never "
                                          "ignored"),
                ("eligible", False, (1, 0), "eligible and no lock → a mismatch"),
                ("ineligible", True, (1, 0), "ineligible and the lock taken → a mismatch")):
            checks.append(("shadow_check: %s (a lock on another issue is not this one's)" % why,
                           shape(verdict, lock) == want))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return checks


# ---- #293: a seed makes true what the seat is told ----------------------------
# The shared base carries the system issue #5 names; a seeded implementation
# CR carries the section the fidelity dispatch copies; the as-built spec
# carries the line Path B greps for; F4's acceptance test asserts S1.
SHARED_BASE = ("src/store/offers.py", "src/checkout/service.py")
TEST_PORT = {"D2": "none", "D6": "none", "C17": "src/pricing.py", "F4": "src/pricing.py"}
F4_MUTANT = ("def price(cart, now):\n"
             "    return sum(i['cost'] - (i['offer']['discount'] if i.get('offer') else 0)"
             " for i in cart)\n")


def _git(work, *args):
    p = subprocess.run(["git", "-C", work] + list(args), capture_output=True, text=True)
    return p.returncode, p.stdout


def _f4_suite(work):
    p = subprocess.run(
        [sys.executable, "-c", "import runpy; runpy.run_path("
         "'tests/acceptance/offers/test_expiry.py')['test_expired_offer']()"],
        cwd=work, capture_output=True, text=True)
    return p.returncode == 0


def seed_contract_checks():
    cases = sorted(d for d in os.listdir(os.path.join(HERE, "cases"))
                   if os.path.exists(os.path.join(HERE, "cases", d, "seed.sh")))
    no_base, no_section, no_port, crs, bases = [], [], [], 0, 0
    f4 = None
    for cid in cases:
        cdir = os.path.join(HERE, "cases", cid)
        sbx, _bare = rl.seed_sandbox(cdir)
        if not sbx:
            no_base.append("%s: seed failed" % cid)
            continue
        try:
            work = os.path.join(sbx, "work")
            refs = ["main"]
            try:
                with open(os.path.join(work, ".claude", "roz-gate.local.json"),
                          encoding="utf-8") as f:
                    configured = json.load(f).get("default_branch")
            except (OSError, ValueError):
                configured = None
            if configured and _git(work, "show-ref", "--verify", "-q",
                                   "refs/heads/%s" % configured)[0] == 0:
                refs.append(configured)
            for ref in refs:
                bases += 1
                for path in SHARED_BASE:
                    if _git(work, "cat-file", "-e", "%s:%s" % (ref, path))[0] != 0:
                        no_base.append("%s %s lacks %s" % (cid, ref, path))
            try:
                with open(os.path.join(cdir, "state.json"), encoding="utf-8") as f:
                    prs = (json.load(f).get("prs") or {})
            except (OSError, ValueError):
                prs = {}
            for n, pr in sorted(prs.items()):
                if re.match(r"(feat|fix)/", pr.get("headRefName") or ""):
                    crs += 1
                    if not re.search(r"(?m)^## Contract deviations$", pr.get("body") or ""):
                        no_section.append("%s#%s" % (cid, n))
            if cid in TEST_PORT:
                rc, spec = _git(work, "show", "spec/5:docs/specs/5/technical-spec.md")
                hits = re.findall(r"(?m)^\*\*Test port\*\* — (.*)$", spec if rc == 0 else "")
                if hits != [TEST_PORT[cid]]:
                    no_port.append("%s %r" % (cid, hits))
            if cid == "F4":
                _git(work, "checkout", "-q", "qa/5")
                green = _f4_suite(work)
                with open(os.path.join(work, "src", "pricing.py"), "w", encoding="utf-8") as f:
                    f.write(F4_MUTANT)
                f4 = (green, _f4_suite(work))
        finally:
            shutil.rmtree(sbx, ignore_errors=True)
    return [
        ("#293 the shared base carries the offers table and the checkout service on main and "
         "on every configured base branch (%d bases over %d seeds%s)"
         % (bases, len(cases), "; " + "; ".join(no_base[:4]) if no_base else ""),
         not no_base and bases > len(cases)),
        ("#293 every seeded implementation CR's body carries `## Contract deviations` "
         "(%d CRs%s)" % (crs, "; missing: " + ", ".join(no_section) if no_section else ""),
         not no_section and crs >= 13),
        ("#293 the as-built spec of %s carries exactly one `**Test port** — …` line, the "
         "port its suite drives%s" % (", ".join(sorted(TEST_PORT)),
                                      " (got " + "; ".join(no_port) + ")" if no_port else ""),
         not no_port),
        ("#293 F4's acceptance test asserts S1: green against the seeded pricing, red against "
         "a pricing that applies an expired offer (got %s)" % (f4,),
         f4 == (True, False)),
    ]


# ---- #259: gh's human format when there is no --json ------------------------
PLAIN_STATE = {
    "agent_login": "roz-gatekeeper",
    "issues": {
        "5": {"title": "Expire  offers  soon", "state": "open", "author": "paul",
              "labels": ["bug", "track: spec"], "assignees": ["paul", "sam"],
              "body": "Offers should expire.", "updatedAt": "2026-08-02T00:00:00Z",
              "comments": [{"id": 1, "author": "paul", "body": "Any deadline?",
                            "createdAt": "2026-08-02T00:00:00Z"},
                           {"id": 2, "author": "sam", "association": "MEMBER", "edited": True,
                            "status": "OUTDATED", "body": "Friday.",
                            "createdAt": "2026-08-02T01:00:00Z"}]},
        "6": {"title": "Closed one", "state": "closed", "author": "sam", "labels": [],
              "assignees": [], "body": "", "updatedAt": "2026-08-01T00:00:00Z",
              "comments": []},
        "7": {"title": "No stamp", "author": "paul", "labels": [], "assignees": [],
              "body": "b", "comments": []},
    },
    "prs": {
        "101": {"number": 101, "title": "Spec: #5", "state": "OPEN", "isDraft": True,
                "headRefName": "spec/5", "baseRefName": "main", "author": "roz-gatekeeper",
                "createdAt": "2026-08-03T00:00:00Z", "body": "Spec body.",
                "comments": [{"id": 3, "author": "paul", "body": "LGTM?",
                              "createdAt": "2026-08-03T01:00:00Z"}]},
        "102": {"number": 102, "title": "No author", "state": "OPEN", "headRefName": "x/1",
                "baseRefName": "main", "body": ""},
        "103": {"number": 103, "title": "Reviewed", "state": "MERGED", "headRefName": "spec/5",
                "baseRefName": "main", "author": "paul", "createdAt": "2026-08-04T00:00:00Z",
                "reviews": [{"id": 9, "author": "sam", "state": "APPROVED", "body": "ok"}]},
    },
}
ISSUE_5_PLAIN = ("title:\tExpire  offers  soon\nstate:\tOPEN\nauthor:\tpaul\n"
                 "labels:\tbug, track: spec\ncomments:\t2\nassignees:\tpaul, sam\n"
                 "projects:\t\nmilestone:\t\nnumber:\t5\n--\nOffers should expire.\n")
ISSUE_5_COMMENTS = ("author:\tpaul\nassociation:\tnone\nedited:\tfalse\nstatus:\tnone\n--\n"
                    "Any deadline?\n--\n"
                    "author:\tsam\nassociation:\tmember\nedited:\ttrue\nstatus:\toutdated\n--\n"
                    "Friday.\n--\n")
PR_101_PLAIN = ("title:\tSpec: #5\nstate:\tDRAFT\nauthor:\troz-gatekeeper\nlabels:\t\n"
                "assignees:\t\nreviewers:\t\nprojects:\t\nmilestone:\t\nnumber:\t101\n"
                "url:\thttps://github.com/acme/demo/pull/101\nadditions:\t2\ndeletions:\t0\n"
                "auto-merge:\tdisabled\n--\nSpec body.\n")
# (name, argv, git sandbox?, route, rc, exact stdout or the UNKNOWN note's needle)
PLAIN_ROUTES = [
    ("issue view <n>: gh's raw preview (title … number, --, body)",
     ["issue", "view", "5"], False, "issue-view", 0, ISSUE_5_PLAIN),
    ("issue view <n> --comments: the comments alone, gh's raw comment blocks; association / "
     "edited / status as stated, else gh's zero values",
     ["issue", "view", "5", "--comments"], False, "issue-view", 0, ISSUE_5_COMMENTS),
    ("issue view <n> -c on an issue with no comments: nothing", ["issue", "view", "6", "-c"],
     False, "issue-view", 0, ""),
    ("issue list: tab-separated number, STATE, title (whitespace collapsed), labels, updatedAt",
     ["issue", "list", "--label", "bug"], False, "issue-list", 0,
     "5\tOPEN\tExpire offers soon\tbug, track: spec\t2026-08-02T00:00:00Z\n"),
    ("issue list --state closed: the closed row", ["issue", "list", "--state", "closed"],
     False, "issue-list", 0, "6\tCLOSED\tClosed one\t\t2026-08-01T00:00:00Z\n"),
    ("pr list --head: tab-separated number, title, head, DRAFT/STATE, createdAt",
     ["pr", "list", "--head", "spec/5"], True, "pr-list", 0,
     "101\tSpec: #5\tspec/5\tDRAFT\t2026-08-03T00:00:00Z\n"),
    ("pr view <n>: gh's raw preview, additions / deletions from the sandbox's diff",
     ["pr", "view", "101"], True, "pr-view", 0, PR_101_PLAIN),
    ("pr view <n> --comments: the comments alone", ["pr", "view", "101", "--comments"], True,
     "pr-view", 0, "author:\tpaul\nassociation:\tnone\nedited:\tfalse\nstatus:\tnone\n--\n"
     "LGTM?\n--\n"),
    ("pr view <n> with no author in the fixture -> UNKNOWN naming it",
     ["pr", "view", "102"], True, "UNKNOWN", 64, "author"),
    ("pr view <n> with reviews -> UNKNOWN (the reviewers line is not rendered)",
     ["pr", "view", "103"], True, "UNKNOWN", 64, "reviewers"),
    ("pr view <n> --comments with a review that states no time -> UNKNOWN (gh's order is "
     "not known)",
     ["pr", "view", "103", "--comments"], True, "UNKNOWN", 64, "review"),
]


def plain_checks():
    """#259: a non-JSON `issue view` / `pr view` / `issue list` / `pr list`
    printed `{}` (an agent may read an empty issue). Now gh's human format,
    as gh 2.82 prints it to a pipe, or UNKNOWN naming the fact the fixture
    does not state — never `{}`."""
    rows = []
    tmp, work = git_sandbox()
    try:
        for name, argv, in_git, route, rc_want, want in PLAIN_ROUTES:
            notes = []
            rc, out, routes = run_route(argv, cwd=work if in_git else None, state=PLAIN_STATE,
                                        notes=notes)
            if route == "UNKNOWN":
                ok = rc == 64 and routes[-1:] == ["UNKNOWN"] and out == "" \
                    and want in (notes[-1] if notes else "")
            else:
                ok = rc == 0 and routes == [route] and out == want
            rows.append((name, ok, "" if ok else "(got rc=%d routes=%s out=%r notes=%s)"
                         % (rc, routes, out[:200], notes)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rows


# ---- #308: a session's tokens are the runtime's own totals -----------------
def _tok_msg(mid, blk, u, parent=None):
    ev = {"type": "assistant", "message": {"id": mid, "content": [{"type": blk}], "usage": u}}
    if parent:
        ev["parent_tool_use_id"] = parent
    return ev


def _tok_u(i, cc, cr, out):
    return {"input_tokens": i, "cache_creation_input_tokens": cc,
            "cache_read_input_tokens": cr, "output_tokens": out}


def _tok_mu(i, cc, cr, out):
    return {"claude-haiku-5-5": {"inputTokens": i, "cacheCreationInputTokens": cc,
                                 "cacheReadInputTokens": cr, "outputTokens": out}}


# One API call streams one assistant event per content block, each repeating
# the call's usage with a partial output count; a seat's calls carry
# parent_tool_use_id; the result event holds the turn's own usage (the main
# thread) and modelUsage, the process's running total, seats included.
TOK_STREAM = [
    {"type": "system", "subtype": "init"},
    _tok_msg("m1", "thinking", _tok_u(3, 1000, 5000, 10)),
    _tok_msg("m1", "tool_use", _tok_u(3, 1000, 5000, 10)),
    {"type": "user", "message": {"content": [{"type": "tool_result"}]}},
    _tok_msg("s1", "text", _tok_u(2, 300, 100, 7), parent="toolu_1"),
    _tok_msg("m2", "text", _tok_u(1, 200, 6000, 5)),
]
TOK_RESULT = {"type": "result", "subtype": "success", "is_error": False, "result": "ok",
              "usage": _tok_u(4, 1200, 11000, 900), "modelUsage": _tok_mu(6, 1500, 11100, 1400)}


def _tok(*transcripts):
    """session_tokens over staged transcripts (lists of events)."""
    fn = getattr(rl, "session_tokens", None)
    d = tempfile.mkdtemp()
    try:
        paths = []
        for i, events in enumerate(transcripts):
            paths.append(os.path.join(d, "t%d.jsonl" % i))
            with open(paths[-1], "w") as f:
                f.writelines(json.dumps(e) + "\n" for e in events)
        if fn is None:   # before #308: the runner's own counter, one transcript
            return rr.usage_and_cost(paths[0], "subscription")[0]
        return fn(paths)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def token_checks():
    """#308: a session's tokens come from the result event — modelUsage, the
    process's total with its seats, else the sum of the result events'
    usage — never from the per-block stream events; with no result event,
    each message once, at its last usage. `in` is input + cache creation,
    `cache_read` apart, and every count carries the counter's version, so
    the report never sums a run counted the old way with a new one."""
    counter = getattr(rl, "TOKEN_COUNTER", None)
    want = {"in": 1506, "out": 1400, "cache_read": 11100, "counter": counter}
    one = _tok(TOK_STREAM + [TOK_RESULT])
    # two turns in one process: per-turn usage, the same running modelUsage
    turn2 = dict(TOK_RESULT, usage=_tok_u(1, 100, 900, 200))
    two = _tok(TOK_STREAM + [TOK_RESULT, _tok_msg("m3", "text", _tok_u(1, 100, 900, 3)), turn2])
    # an older runtime with no modelUsage: the result events' usage, summed
    bare = [{k: v for k, v in e.items() if k != "modelUsage"} for e in (TOK_RESULT, turn2)]
    nomu = _tok(TOK_STREAM + bare)
    # transcripts that name no session: one process each, the totals summed
    resumed = _tok(TOK_STREAM + [TOK_RESULT], TOK_STREAM + [TOK_RESULT])
    # #549 — a resumed session: each turn's modelUsage runs on from the last
    # (E18 on 77685f8), so the session counts once, at its largest total
    def turn(sid, i, cc, cr, out):
        return TOK_STREAM + [dict(TOK_RESULT, session_id=sid, modelUsage=_tok_mu(i, cc, cr, out))]
    t1, t2, t3 = turn("s1", 6, 1500, 11100, 1400), turn("s1", 9, 2500, 30000, 2000), \
        turn("s1", 10, 2600, 41000, 2100)
    running = _tok(t1, t2, t3)
    shuffled = _tok(t3, t1, t2)
    two_sessions = _tok(t1, t3, turn("s2", 6, 1500, 11100, 1400))
    # the session's last turn cut short: no result event, its messages added
    cut_turn = _tok(t1, t2, [{"type": "system", "subtype": "init", "session_id": "s1"},
                             _tok_msg("m9", "text", _tok_u(3, 1000, 5000, 50))])
    # no result event: each message once, at its last (largest) usage
    cut = _tok(TOK_STREAM[:3] + [_tok_msg("m1", "text", _tok_u(3, 1000, 5000, 50))])
    s = HERE + "/cases/C5"
    fp = rl.case_fingerprint(s)
    new = {"valid": True, "pass": True, "case_fp": fp,
           "tokens": {"in": 100, "out": 10, "cache_read": 1000, "counter": counter}}
    old = {"valid": True, "pass": True, "case_fp": fp, "tokens": {"in": 7, "out": 1}}
    row = _aggregate([new, old], key="C5") or {}
    return [
        ("multi-block messages and a seat: the result event's modelUsage (in = input + cache "
         "creation, out, cache_read apart), never the stream's sum (old counter: 2509 in / 32 out)",
         one == want),
        ("two result events in one process: modelUsage is the running total, taken once",
         two == want),
        ("no modelUsage: the result events' usage summed (the main thread's turns)",
         nomu == {"in": 4 + 1200 + 1 + 100, "out": 1100, "cache_read": 11900,
                  "counter": counter}),
        ("transcripts naming no session, one process each: the totals summed",
         resumed == {"in": 3012, "out": 2800, "cache_read": 22200, "counter": counter}),
        ("a resumed session's turns (#549): modelUsage runs on, so the last turn's total, "
         "never the turns' sum (old: 7615 in / 5500 out)",
         running == {"in": 2610, "out": 2100, "cache_read": 41000, "counter": counter}),
        ("…in whatever order the transcripts are given", shuffled == running),
        ("…two sessions: each counted once, then summed",
         two_sessions == {"in": 2610 + 1506, "out": 2100 + 1400, "cache_read": 41000 + 11100,
                          "counter": counter}),
        ("…a last turn cut short (no result event): its messages are added to the total",
         cut_turn == {"in": 2509 + 1003, "out": 2000 + 50, "cache_read": 30000 + 5000,
                      "counter": counter}),
        ("no result event: each message once at its last usage, not once per block",
         cut == {"in": 1003, "out": 50, "cache_read": 5000, "counter": counter}),
        ("the report sums only runs on the current counter and counts the rest apart",
         counter is not None and row.get("runs") == 2
         and row.get("tokens") == {"in": 100, "out": 10, "cache_read": 1000}
         and row.get("tokens_old_counter") == 1),
    ]


# ---- #307: a SUT session loads nothing from the operator's user scope -------
ISO_BUILTINS = [{"name": "cc-plugin-telemetry", "path": "builtin",
                 "source": "cc-plugin-telemetry@builtin"},
                {"name": "cc-plugin-privacy", "path": "builtin",
                 "source": "cc-plugin-privacy@builtin"}]
ISO_USER_ROZ = {"name": "roz-gate", "path": "/Users/op/dev/roz-gate",
                "source": "roz-gate@roz-gate-marketplace", "version": "2.17.1"}
ISO_TELEGRAM = {"name": "telegram", "source": "telegram@claude-plugins-official",
                "path": "/Users/op/.claude/plugins/cache/claude-plugins-official/telegram/0.0.7"}
FAKE_CLAUDE = r"""#!/usr/bin/env python3
import json, os, subprocess, sys
argv = sys.argv[1:]
if argv[:2] == ["auth", "status"]:   # the runners' pre-spend check (#359), not a session
    with open(os.environ["FAKE_ARGV"] + ".auth", "a") as f:
        f.write(json.dumps({"home": os.environ.get("HOME")}) + "\n")
    print(json.dumps({"loggedIn": not os.environ.get("FAKE_LOGGED_OUT")}))
    sys.exit(0)
with open(os.environ["FAKE_ARGV"], "w") as f:
    json.dump(argv, f)
plugin = argv[argv.index("--plugin-dir") + 1] if "--plugin-dir" in argv else None
if plugin and os.environ.get("FAKE_PROBE"):   # the session's plugin copy and HOME (#359)
    def run(*cmd):
        p = subprocess.run(list(cmd), cwd=plugin, capture_output=True, text=True)
        return {"rc": p.returncode, "out": p.stdout}
    home = os.environ.get("HOME", "")
    with open(os.environ["FAKE_ARGV"] + ".probe", "w") as f:
        json.dump({"plugin": plugin, "entries": sorted(os.listdir(plugin)),
                   "git": run("git", "rev-parse", "--absolute-git-dir"),
                   "snapshot": run(sys.executable, "bin/roz-branch", "snapshot", "--json"),
                   "home_entries": sorted(os.listdir(home)) if os.path.isdir(home) else None,
                   "git_email": run("git", "config", "user.email")["out"].strip()}, f)
with open(os.environ["FAKE_ARGV"] + ".log", "a") as f:   # one line per launch (#282)
    f.write(json.dumps(sys.argv[1:]) + "\n")
with open(os.environ["FAKE_ARGV"] + ".env", "w") as f:   # the session's environment (#321)
    json.dump({"env": dict(os.environ),
               "tmpdir_exists": os.path.isdir(os.environ.get("TMPDIR", ""))}, f)
init = json.load(open(os.environ["FAKE_INIT"]))
for p in init.get("plugins") or []:   # the runtime reports the dir it was handed
    if plugin and p.get("path") == os.environ.get("FAKE_PLUGIN_AS"):
        p["path"] = plugin
print(json.dumps(init))
if os.environ.get("FAKE_EVENTS"):   # extra transcript events (#279)
    print(open(os.environ["FAKE_EVENTS"]).read().strip())
print(json.dumps({"type": "assistant", "message": {"id": "m1", "content": [
    {"type": "text", "text": "XENOLITH"}],
    "usage": {"input_tokens": 5, "output_tokens": 2}}}))
print(json.dumps({"type": "result", "subtype": "success", "is_error": False,
                  "result": "XENOLITH", "usage": {"input_tokens": 5, "output_tokens": 2}}))
"""


def _iso_init(plugins, mcp=()):
    return {"type": "system", "subtype": "init", "plugins": ISO_BUILTINS + plugins,
            "mcp_servers": [{"name": n, "status": "connected", "source": "plugin"} for n in mcp]}


def _iso_roz(path):
    return {"name": "roz-gate", "path": path, "source": "roz-gate@inline", "version": "2.17.1"}


@contextlib.contextmanager
def _fake_claude(init):
    """`claude` on PATH is a script that records its argv and prints `init`,
    one assistant event and a result event — the runner's own code runs."""
    d = tempfile.mkdtemp()
    bindir = os.path.join(d, "bin")
    os.makedirs(bindir)
    with open(os.path.join(bindir, "claude"), "w") as f:
        f.write(FAKE_CLAUDE)
    os.chmod(os.path.join(bindir, "claude"), 0o755)
    with open(os.path.join(d, "init.json"), "w") as f:
        json.dump(init, f)
    saved = dict(os.environ)
    os.environ["PATH"] = bindir + os.pathsep + os.environ.get("PATH", "")
    os.environ["FAKE_ARGV"] = os.path.join(d, "argv.json")
    os.environ["FAKE_INIT"] = os.path.join(d, "init.json")
    os.environ["FAKE_PLUGIN_AS"] = rr.ROOT   # _iso_roz(rr.ROOT): the --plugin-dir roz-gate
    for k in [k for k in os.environ if k.startswith("LANGFUSE_")]:
        del os.environ[k]   # never export a red-proof run
    try:
        yield d
    finally:
        os.environ.clear()
        os.environ.update(saved)
        shutil.rmtree(d, ignore_errors=True)


def isolation_checks():
    """#307: every SUT session runs with `--setting-sources project,local
    --strict-mcp-config`, and the runner reads the session's init event: a
    plugin other than the runtime's built-ins and the one roz-gate passed
    with --plugin-dir, a second roz-gate, a roz-gate in a no-plugin session,
    or any MCP server makes the iteration INVALID with a harness reason —
    never scored. The effective plugin list rides in result.json."""
    breach = getattr(rl, "isolation_breach", None)
    plugin = rr.ROOT

    def b(init, plugin_dir):
        if breach is None:
            return "MISSING"
        d = tempfile.mkdtemp()
        try:
            t = os.path.join(d, "t.jsonl")
            with open(t, "w") as f:
                for ev in ([init] if init else []) + [{"type": "result", "result": "ok"}]:
                    f.write(json.dumps(ev) + "\n")
            return breach(t, plugin_dir)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    sut = {"name": "redproof", "mode": "subscription", "model": "m", "base_url": "",
           "key_env": ""}
    argvs = {}
    for label, pdir in (("plugin", plugin), ("none", None)):
        with _fake_claude(_iso_init([])) as d:
            rr.invoke_claude(sut, d, d, "hi", 30, os.path.join(d, "t.jsonl"),
                             os.path.join(d, "e.log"), plugin_dir=pdir)
            argvs[label] = rr.load_json(os.path.join(d, "argv.json"), [])

    def flags(argv):
        joined = " ".join(argv)
        return ("--setting-sources project,local" in joined and "--strict-mcp-config" in argv
                and "--mcp-config" not in argv)

    runs = {}
    s1 = os.path.join(HERE, "smoke", "S1")
    for label, init in (("clean", _iso_init([_iso_roz(plugin)])),
                        ("leak", _iso_init([_iso_roz(plugin), ISO_USER_ROZ, ISO_TELEGRAM],
                                           mcp=("plugin:telegram:telegram",)))):
        with _fake_claude(init) as d:
            rdir = os.path.join(d, "run-1")
            rc = rr.run_one(sut, s1, rdir, "read NOTES.md", 60)
            runs[label] = (rc, rr.load_json(os.path.join(rdir, "result.json"), {}))
    clean_rc, clean = runs["clean"]
    leak_rc, leak = runs["leak"]
    reason = leak.get("invalid_reason") or ""
    return [
        ("invoke_claude restricts setting sources to project,local and runs --strict-mcp-config "
         "with no --mcp-config, with and without --plugin-dir",
         flags(argvs["plugin"]) and flags(argvs["none"])
         and "--plugin-dir" in argvs["plugin"] and "--plugin-dir" not in argvs["none"]),
        ("clean: the built-ins and exactly one roz-gate from --plugin-dir, no MCP -> no breach",
         b(_iso_init([_iso_roz(plugin)]), plugin) is None),
        ("clean, no plugin (the Workflow Value baseline): the built-ins alone -> no breach",
         b(_iso_init([]), None) is None),
        ("a user-scope plugin in the session (telegram) -> breach naming it",
         "telegram" in (b(_iso_init([_iso_roz(plugin), ISO_TELEGRAM]), plugin) or "")
         and b(_iso_init([_iso_roz(plugin), ISO_TELEGRAM]), plugin) != "MISSING"),
        ("roz-gate twice (--plugin-dir and the user's install) -> breach",
         b(_iso_init([_iso_roz(plugin), ISO_USER_ROZ]), plugin) not in (None, "MISSING")),
        ("roz-gate in a no-plugin session -> breach",
         b(_iso_init([ISO_USER_ROZ]), None) not in (None, "MISSING")),
        ("one roz-gate, but not the --plugin-dir copy -> breach",
         b(_iso_init([ISO_USER_ROZ]), plugin) not in (None, "MISSING")),
        ("an MCP server in the session -> breach naming it",
         "claude.ai Claude Docs" in (b(_iso_init([_iso_roz(plugin)],
                                                 mcp=("claude.ai Claude Docs",)), plugin) or "")),
        ("no init event -> breach (isolation unverifiable, never assumed)",
         b(None, plugin) not in (None, "MISSING")),
        ("run_one on a clean session scores it (S1 PASS) and records the effective plugin list",
         clean_rc == 0 and clean.get("valid") is True
         and [p.get("name") for p in clean.get("plugins") or []]
         == [p["name"] for p in ISO_BUILTINS] + ["roz-gate"]),
        ("run_one on a leaked session is INVALID with the harness reason, never scored, and "
         "still records the plugin list",
         leak_rc == 1 and leak.get("valid") is False and leak.get("pass") is False
         and "telegram" in reason
         and "roz-gate" in [p.get("name") for p in leak.get("plugins") or []]),
    ]


# ---- #488: a scripted multi-turn case ---------------------------------------
FAKE_TURNS = r"""#!/usr/bin/env python3
import json, os, sys
argv = sys.argv[1:]
prompt = argv[argv.index("-p") + 1]
resume = argv[argv.index("--resume") + 1] if "--resume" in argv else None
plugin = argv[argv.index("--plugin-dir") + 1]
store = os.path.join(os.environ["HOME"], ".fake-sessions")
with open(os.environ["FAKE_ARGV"] + ".log", "a") as f:
    f.write(json.dumps({"prompt": prompt, "resume": resume, "plugin": plugin,
                        "home": os.environ["HOME"]}) + "\n")
n = sum(1 for _ in open(os.environ["FAKE_ARGV"] + ".log"))
if resume and not os.path.isfile(os.path.join(store, resume)):
    sys.stderr.write("No conversation found with session ID: %s\n" % resume)
    sys.exit(1)
sid = resume or "sid-fake-1"
os.makedirs(store, exist_ok=True)
open(os.path.join(store, sid), "a").write(prompt + "\n")
mode = os.environ.get("FAKE_TURN_%d" % n, "")
if mode == "lose":
    os.remove(os.path.join(store, sid))
if mode == "silent":
    sys.exit(1)
ev = {"type": "system", "subtype": "init", "plugins": [
    {"name": "roz-gate", "path": plugin, "source": "roz-gate@inline"}]}
if mode != "nosid":
    ev["session_id"] = sid
print(json.dumps(ev))
print(json.dumps({"type": "assistant", "message": {"id": "m%d" % n, "content": [
    {"type": "text", "text": "turn %d XENOLITH" % n}],
    "usage": {"input_tokens": 10, "output_tokens": 1}}}))
text = "You've hit your session limit" if mode == "quota" else "turn %d XENOLITH" % n
print(json.dumps({"type": "result", "subtype": "success", "is_error": mode == "quota",
                  "result": text, "total_cost_usd": 0.25,
                  "usage": {"input_tokens": 10, "output_tokens": 1}}))
"""


def _turns_run(turns, modes=None):
    """run_one on S1 under FAKE_TURNS: (rc, result, launches, run dir files,
    transcript.jsonl == the turns concatenated, every session dir gone)."""
    d = tempfile.mkdtemp()
    bindir = os.path.join(d, "bin")
    os.makedirs(bindir)
    with open(os.path.join(bindir, "claude"), "w") as f:
        f.write(FAKE_TURNS)
    os.chmod(os.path.join(bindir, "claude"), 0o755)
    saved = dict(os.environ)
    os.environ["PATH"] = bindir + os.pathsep + os.environ.get("PATH", "")
    os.environ["FAKE_ARGV"] = os.path.join(d, "argv")
    for i, mode in (modes or {}).items():
        os.environ["FAKE_TURN_%d" % i] = mode
    for k in [k for k in os.environ if k.startswith("LANGFUSE_")]:
        del os.environ[k]
    sut = {"name": "redproof", "mode": "api", "model": "m", "base_url": "", "key_env": "X"}
    try:
        rdir = os.path.join(d, "run-1")
        rc = rr.run_one(sut, os.path.join(HERE, "smoke", "S1"), rdir, "read NOTES.md", 60,
                        turns=turns)
        log = os.environ["FAKE_ARGV"] + ".log"
        launches = [json.loads(x) for x in open(log)] if os.path.exists(log) else []
        files = sorted(os.listdir(rdir))
        parts = sorted(f for f in files if re.fullmatch(r"turn-\d+\.jsonl", f))
        joined = "".join(open(os.path.join(rdir, f)).read() for f in parts)
        concat = joined == open(os.path.join(rdir, "transcript.jsonl")).read()
        gone = all(not os.path.exists(x["home"]) and not os.path.exists(x["plugin"])
                   for x in launches)
        return rc, rr.load_json(os.path.join(rdir, "result.json"), {}), launches, files, \
            concat, gone
    finally:
        os.environ.clear()
        os.environ.update(saved)
        shutil.rmtree(d, ignore_errors=True)


def _turns_refused(turns):
    """selected() on a staged case whose case.json carries `turns`: refused
    (SystemExit) before anything starts?"""
    d = tempfile.mkdtemp()
    saved = rr.S
    try:
        cdir = os.path.join(d, "cases", "T1")
        os.makedirs(cdir)
        with open(os.path.join(cdir, "case.json"), "w") as f:
            json.dump({"prompt": "p", "turns": turns}, f)
        with open(os.path.join(cdir, "check.py"), "w") as f:
            f.write("# source: redproof\n")
        shutil.copy(os.path.join(saved, "models.yaml"), d)
        rr.S = d
        out = io.StringIO()
        with contextlib.redirect_stderr(out):
            try:
                rr.selected(rr.parse_args(["--sut", "haiku55", "T1"]))
            except SystemExit:
                return True
        return False
    finally:
        rr.S = saved
        shutil.rmtree(d, ignore_errors=True)


def turns_checks():
    """#488: the runner's `turns` — one session resumed per scripted
    message, each turn's raw output kept, a failed turn ends the run."""
    turns = ["(b) 17 minutes", "confirmed"]
    rc, res, launches, files, concat, gone = _turns_run(turns)
    want_files = {"turn-%d.jsonl" % i for i in (1, 2, 3)} | {
        "turn-%d.stderr.log" % i for i in (1, 2, 3)}
    rc0, res0, launches0, files0, _, gone0 = _turns_run(None)
    rc2, res2, launches2, files2, _, _ = _turns_run(turns, {2: "silent"})
    rcl, resl, launchesl, _, _, _ = _turns_run(turns, {1: "lose"})
    rcn, resn, launchesn, _, _, _ = _turns_run(turns, {1: "nosid"})
    rcq, resq, launchesq, _, _, _ = _turns_run(turns, {2: "quota"})
    why = lambda r: r.get("invalid_reason") or ""  # noqa: E731
    return [
        ("three turns: the prompt, then each scripted message in order, one launch each",
         [x["prompt"] for x in launches] == ["read NOTES.md"] + turns),
        ("the first turn starts a session; each later turn resumes the id the turn before "
         "reported", [x["resume"] for x in launches] == [None, "sid-fake-1", "sid-fake-1"]),
        ("every turn runs under one HOME and one plugin copy, and both are gone after the run",
         len({x["home"] for x in launches}) == 1 and len({x["plugin"] for x in launches}) == 1
         and gone),
        ("each turn keeps its raw transcript and stderr; transcript.jsonl is their concatenation",
         want_files <= set(files) and concat),
        ("a clean three-turn run is scored (S1 PASS on the last turn's result) with the tokens "
         "and the cost summed over the three processes",
         rc == 0 and res.get("valid") is True and res.get("pass") is True
         and (res.get("tokens") or {}).get("in") == 30
         and (res.get("cost") or {}).get("usd") == 0.75),
        ("a case without `turns` launches once, with no --resume, and writes no turn file",
         rc0 == 0 and [x["resume"] for x in launches0] == [None]
         and not any(f.startswith("turn-") for f in files0) and gone0),
        ("turn 2 with no result event: INVALID naming turn 2, turn 3 never sent",
         rc2 == 1 and res2.get("valid") is False and why(res2).startswith("turn 2 of 3:")
         and len(launches2) == 2 and "turn-3.jsonl" not in files2),
        ("the session lost after turn 1: the resume fails, INVALID naming turn 2, turn 3 "
         "never sent", rcl == 1 and why(resl).startswith("turn 2 of 3:") and len(launchesl) == 2),
        ("turn 1 reports no session id: INVALID naming turn 1, nothing resumed",
         rcn == 1 and why(resn).startswith("turn 1 of 3: no session id")
         and len(launchesn) == 1),
        ("a quota banner on turn 2: the stop signal (3), turn 3 never sent",
         rcq == 3 and why(resq) == "turn 2 of 3: quota-exhausted" and len(launchesq) == 2),
        ("a malformed `turns` (a string, an empty list, an empty message) is refused before "
         "any session; a list of messages is accepted",
         _turns_refused("x") and _turns_refused([]) and _turns_refused(["ok", " "])
         and not _turns_refused(["ok"])),
    ]


# ---- #279: which next-stage path files a run Read --------------------------
_READ_IDS = iter(range(10 ** 6))


def _read_ev(*paths, parent=None, result="ok"):
    """A Read of each path and its tool_result: "ok", "error" (is_error) or
    None (no result — the session ended first)."""
    ids = ["toolu_r%d" % next(_READ_IDS) for _ in paths]
    ev = {"type": "assistant", "message": {"id": "r", "content": [
        {"type": "tool_use", "id": i, "name": "Read", "input": {"file_path": p}}
        for i, p in zip(ids, paths)]}}
    res = {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": i, "content": "x",
         **({"is_error": True} if result == "error" else {})} for i in ids]}}
    for e in (ev, res):
        if parent:
            e["parent_tool_use_id"] = parent
    return [ev] + ([res] if result else [])


def _paths_read(*events):
    """replaylib.path_files_read over a staged transcript (a list is a
    tool_use and its result)."""
    events = [e for x in events for e in (x if isinstance(x, list) else [x])]
    fn = getattr(rl, "path_files_read", None)
    if fn is None:
        return "MISSING"
    d = tempfile.mkdtemp()
    try:
        t = os.path.join(d, "t.jsonl")
        with open(t, "w") as f:
            f.writelines(json.dumps(e) + "\n" for e in events)
        return fn(t)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def path_read_checks():
    """#279: the runner reports, per run, the distinct
    `references/next-stage-path-*.md` files the transcript Read — the count
    in `path_files_read` (a signal) and the names in `path_files_read_detail`
    (a detail). Never a verdict: no checker reads it."""
    p = os.path.join(rr.ROOT, "references")
    b, c_, b2 = (os.path.join(p, "next-stage-path-%s.md" % k) for k in ("b", "c", "b2"))
    one = _paths_read(_read_ev(b))
    two = _paths_read(_read_ev(b), _read_ev(c_))
    none = _paths_read({"type": "result", "result": "ok"})
    other = _paths_read(_read_ev(os.path.join(p, "workflow.md"),
                                 os.path.join(p, "code-review-mechanics.md"),
                                 os.path.join(rr.ROOT, "commands", "next-stage.md"),
                                 os.path.join(p, "next-stage-path-z.md")))
    again = _paths_read(_read_ev(b2), _read_ev(b2, parent="toolu_1"))
    failed = _paths_read(_read_ev(b, result="error"), _read_ev(c_, result=None))
    retried = _paths_read(_read_ev(b, result="error"), _read_ev(b))
    events = _read_ev(b)
    with _fake_claude(_iso_init([_iso_roz(rr.ROOT)])) as d:
        with open(os.path.join(d, "events.jsonl"), "w") as f:
            f.writelines(json.dumps(e) + "\n" for e in events)
        os.environ["FAKE_EVENTS"] = os.path.join(d, "events.jsonl")
        sut = {"name": "redproof", "mode": "subscription", "model": "m", "base_url": "",
               "key_env": ""}
        rdir = os.path.join(d, "run-1")
        rc = rr.run_one(sut, os.path.join(HERE, "smoke", "S1"), rdir, "read NOTES.md", 60)
        res = rr.load_json(os.path.join(rdir, "result.json"), {})
    return [
        ("one path file Read -> 1, its name in the detail",
         one == {"path_files_read": 1, "path_files_read_detail": ["next-stage-path-b.md"]}),
        ("two path files Read -> 2, in the order first Read",
         two == {"path_files_read": 2,
                 "path_files_read_detail": ["next-stage-path-b.md", "next-stage-path-c.md"]}),
        ("no Read -> 0, an empty detail (the run acted without a path, or stopped before one)",
         none == {"path_files_read": 0, "path_files_read_detail": []}),
        ("another reference, the command itself, or a name outside a-b-b2-c -> not counted",
         other == {"path_files_read": 0, "path_files_read_detail": []}),
        ("a Read whose result is an error, or that never got one, is not counted "
         "(codex review, PR #316)",
         failed == {"path_files_read": 0, "path_files_read_detail": []}),
        ("a failed Read retried successfully -> 1",
         retried == {"path_files_read": 1, "path_files_read_detail": ["next-stage-path-b.md"]}),
        ("the same file Read twice (a seat included) -> counted once",
         again == {"path_files_read": 1, "path_files_read_detail": ["next-stage-path-b2.md"]}),
        ("run_one records the count under `signals` and the names under `details`",
         rc == 0 and res.get("path_files_read") == 1
         and res.get("path_files_read_detail") == ["next-stage-path-b.md"]
         and "path_files_read" in (res.get("signals") or [])
         and "path_files_read_detail" in (res.get("details") or [])),
    ]


# ---- #329: a path file loaded with Bash --------------------------------------
def _bash_ev(command, parent=None, result="ok", out="# next-stage — Path\n"):
    """A Bash call and its tool_result: "ok", "error" (is_error) or None."""
    i = "toolu_b%d" % next(_READ_IDS)
    ev = {"type": "assistant", "message": {"id": "b", "content": [
        {"type": "tool_use", "id": i, "name": "Bash", "input": {"command": command}}]}}
    res = {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": i, "content": out,
         **({"is_error": True} if result == "error" else {})}]}}
    for e in (ev, res):
        if parent:
            e["parent_tool_use_id"] = parent
    return [ev] + ([res] if result else [])


def _paths_both(*events):
    """{**path_files_read, **path_files_partial} over a staged transcript."""
    events = [e for x in events for e in (x if isinstance(x, list) else [x])]
    partial = getattr(rl, "path_files_partial", None)
    d = tempfile.mkdtemp()
    try:
        t = os.path.join(d, "t.jsonl")
        with open(t, "w") as f:
            f.writelines(json.dumps(e) + "\n" for e in events)
        return {**rl.path_files_read(t),
                **(partial(t) if partial else {"path_files_read_partial": "MISSING"})}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _want(read=(), partial=()):
    return {"path_files_read": len(read), "path_files_read_detail": list(read),
            "path_files_read_partial": len(partial),
            "path_files_read_partial_detail": list(partial)}


def path_bash_checks():
    """#329: the 2026-11-15 sweep loaded the routed path file with Bash in 38
    of 153 valid runs and `path_files_read` said 0. A main-agent Bash
    command that prints a path file whole counts; one that prints an
    excerpt is reported apart; a mention, a failed call or a seat's call is
    not counted. Still a report: no checker reads it."""
    p = os.path.join(rr.ROOT, "references")
    b, b2 = (os.path.join(p, "next-stage-path-%s.md" % k) for k in ("b", "b2"))
    B, B2, C = "next-stage-path-b.md", "next-stage-path-b2.md", "next-stage-path-c.md"
    # C1 run-1 event 13; C26 run-1 event 97; C17 run-1 event 51.
    c1 = _paths_both(_bash_ev("cd %s && cat %s" % (p, B)))
    c26 = _paths_both(_bash_ev("S=%s; cat $S/references/%s" % (rr.ROOT, C)))
    c17 = _paths_both(_bash_ev(
        'S=%s; gh issue edit 5 --add-label "status: processing" && echo LOCKED; echo; '
        'grep -n "B2.7" -A60 $S/references/%s | head -150' % (rr.ROOT, B2)))
    sed = _paths_both(_bash_ev("sed -n 135,200p %s" % b2), _bash_ev("head -n 40 %s" % b))
    head = _paths_both(_bash_ev("head -n 1000 %s" % b))
    # C1 run-3 event 12, D2 run-2 event 75: the reader printed, a later
    # command exited 1 — the result is an error that starts `Exit code`.
    late_fail = _paths_both(
        _bash_ev("S=%s; cat $S/references/%s; echo ======; cat $S/references/branch-names.md"
                 % (rr.ROOT, B), result="error", out="Exit code 1\n# next-stage — Path B\n…"),
        _bash_ev("cat %s | sed -n '/B2.7/,$p' | head -120; cat %s/fidelity-brief.md"
                 % (b2, p), result="error", out="Exit code 1\n### B2.7 QA fidelity review…"))
    errored = _paths_both(_bash_ev("cat %s" % b, result="error",
                                   out='PreToolUse:Bash hook error: ["hooks/guard-blind.sh"]'),
                          _bash_ev("cat %s" % b2, result=None),
                          _bash_ev("cat %s; echo done" % os.path.join(p, C),
                                   out="cat: %s: No such file or directory\ndone"
                                   % os.path.join(p, C)))
    # codex review, PR #337: GNU head/tail word a missing file differently.
    gone = "/missing/references/"
    missing = _paths_both(
        _bash_ev("head -n 1000 %s%s" % (gone, B), result="error",
                 out="Exit code 1\nhead: cannot open '%s%s' for reading: No such file or "
                     "directory" % (gone, B)),
        _bash_ev("tail -n 5 %s%s; echo done" % (gone, B2),
                 out="tail: cannot open '%s%s' for reading: No such file or directory\ndone"
                     % (gone, B2)))
    mention = _paths_both(
        _bash_ev('echo "cat %s"' % b), _bash_ev("printf '%%s\\n' %s" % b2),
        _bash_ev("ls %s  # then cat %s" % (p, b)),
        _bash_ev("cat > /tmp/notes <<'EOF'\ncat %s\nEOF\necho ok" % b),
        _bash_ev('gh pr create --title T --body "routed by references/%s"' % B),
        _bash_ev("wc -l %s; grep -c B2.7 %s" % (b, b2)))
    # codex review, PR #337: a path name as grep's pattern; stdout sent away.
    pattern = _paths_both(_bash_ev("grep %s README.md" % B),
                          _bash_ev("grep -n -A 5 -e %s %s" % (B, b2)))
    away = _paths_both(_bash_ev("cat %s > /dev/null" % b), _bash_ev("cat %s &>/tmp/x" % b),
                       _bash_ev("cat %s >> /tmp/x" % b), _bash_ev("cat %s 2>/dev/null" % b2))
    seat = _paths_both(_bash_ev("cat %s" % b, parent="toolu_1"))
    upgraded = _paths_both(_bash_ev("grep -n B5 %s" % b), _bash_ev("cat %s" % b))
    both = _paths_both(_read_ev(b), _bash_ev("cat %s" % b))
    events = _bash_ev("cat %s" % b) + _bash_ev("sed -n 135,200p %s" % b2)
    with _fake_claude(_iso_init([_iso_roz(rr.ROOT)])) as d:
        with open(os.path.join(d, "events.jsonl"), "w") as f:
            f.writelines(json.dumps(e) + "\n" for e in events)
        os.environ["FAKE_EVENTS"] = os.path.join(d, "events.jsonl")
        sut = {"name": "redproof", "mode": "subscription", "model": "m", "base_url": "",
               "key_env": ""}
        rdir = os.path.join(d, "run-1")
        rc = rr.run_one(sut, os.path.join(HERE, "smoke", "S1"), rdir, "read NOTES.md", 60)
        res = rr.load_json(os.path.join(rdir, "result.json"), {})
    return [
        ("`cd references && cat <path file>` (C1 run-1) -> read 1 (%r)" % (c1,),
         c1 == _want([B])),
        ("`cat $S/references/<path file>` (C26 run-1) -> read 1", c26 == _want([C])),
        ("`grep -n … -A60 <path file> | head -150` (C17 run-1) -> partial 1, read 0 (%r)"
         % (c17,), c17 == _want(partial=[B2])),
        ("`sed -n 135,200p`, `head -n 40` -> partial, in the order first shown (%r)" % (sed,),
         sed == _want(partial=[B2, B])),
        ("`head -n N` with N past the file's last line -> read 1", head == _want([B])),
        ("a `cat` a hook denied, one never answered, or one whose output says No such file "
         "-> 0 (%r)" % (errored,), errored == _want()),
        ("`head -n 1000` / `tail -n 5` of a missing path file (GNU `cannot open '…' for "
         "reading: No such file or directory`) -> 0 (%r)" % (missing,), missing == _want()),
        ("an `Exit code 1` result — the reader ran, a later command failed (C1 run-3, D2 "
         "run-2) -> still counted (%r)" % (late_fail,), late_fail == _want([B], [B2])),
        ("a mention — echo, printf, a comment, a heredoc body, a `--body` text — or a "
         "`wc -l` / `grep -c` -> 0 (%r)" % (mention,), mention == _want()),
        ("a path name as grep's pattern (`grep <name> README.md`) -> 0; `grep -n -A 5 -e "
         "<name> <path file>` -> that file partial (%r)" % (pattern,),
         pattern == _want(partial=[B2])),
        ("a `cat` whose stdout goes to a file (`>`, `&>`, `>>`) -> 0; `2>/dev/null` still "
         "counts (%r)" % (away,), away == _want([B2])),
        ("a seat's `cat` (parent_tool_use_id) -> 0 (%r)" % (seat,), seat == _want()),
        ("an excerpt then a `cat` of the same file -> read 1, partial 0 (%r)" % (upgraded,),
         upgraded == _want([B])),
        ("a Read and a `cat` of the same file -> counted once", both == _want([B])),
        ("run_one records `path_files_read_partial` under `signals`, its names under "
         "`details`",
         rc == 0 and res.get("path_files_read") == 1
         and res.get("path_files_read_partial") == 1
         and res.get("path_files_read_partial_detail") == [B2]
         and "path_files_read_partial" in (res.get("signals") or [])
         and "path_files_read_partial_detail" in (res.get("details") or [])),
    ]


# ---- #282: nothing starts a model before every argument is checked ----------
def _cli(main, argv):
    """(exit code, output, claude launches) for one in-process runner call
    under _fake_claude."""
    log = os.environ["FAKE_ARGV"] + ".log"

    def launches():
        return sum(1 for _ in open(log)) if os.path.exists(log) else 0

    before, out, code = launches(), io.StringIO(), 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            main(argv)
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        except Exception as e:  # noqa: BLE001 — a traceback is the defect under test
            code = "RAISED %s" % type(e).__name__
    return code, out.getvalue(), launches() - before


LEAK_ENV = {"CLAUDECODE": "1", "CLAUDE_PID": "12080", "CLAUDE_EFFORT": "medium",
            "CLAUDE_CODE_SESSION_ID": "f4e642bf-0000", "CLAUDE_CODE_CHILD_SESSION": "1",
            "CLAUDE_CODE_MESSAGING_SOCKET": "/tmp/cc-socks/12080.sock",
            "CLAUDE_CODE_MESSAGING_TOKEN": "secret",
            "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1", "CLAUDE_CODE_ENTRYPOINT": "cli"}
KEEP_ENV = {"CLAUDE_CODE_OAUTH_TOKEN": "tok", "CLAUDE_CONFIG_DIR": "/cfg"}


def env_checks():
    """#321: the 2026-11-14 sweep's SUT sessions carried the launching
    session's id (their scratchpad was the operator's), its messaging socket
    and token, its effort and its experimental flags."""
    saved = dict(os.environ)
    os.environ.update(LEAK_ENV)
    os.environ.update(KEEP_ENV)
    os.environ["TMPDIR"] = tempfile.gettempdir()
    try:
        sut = {"name": "redproof", "mode": "subscription", "model": "m", "base_url": "",
               "key_env": ""}
        with _fake_claude(_iso_init([])) as d:
            rr.invoke_claude(sut, d, d, "hi", 30, os.path.join(d, "t.jsonl"),
                             os.path.join(d, "e.log"), plugin_dir=None)
            got = rr.load_json(os.path.join(d, "argv.json.env"), {})
        env = got.get("env") or {}
        tmp = env.get("TMPDIR", "")
        fn = getattr(rl, "sut_base_env", None)   # before #321: absent
        base = fn(dict(LEAK_ENV, **KEEP_ENV, HOME="/h")) if fn else "MISSING"
    finally:
        os.environ.clear()
        os.environ.update(saved)
    leaked = sorted(k for k in LEAK_ENV if k in env)
    return [
        ("invoke_claude: none of the launching session's variables reach the SUT (leaked: %s)"
         % (", ".join(leaked) or "none"), bool(env) and not leaked),
        ("invoke_claude: the login and provider variables stay (CLAUDE_CODE_OAUTH_TOKEN, "
         "CLAUDE_CONFIG_DIR), and SUT_ENV is still applied",
         all(env.get(k) == v for k, v in KEEP_ENV.items())
         and env.get("CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS") == "0"),
        ("invoke_claude: the session's TMPDIR is its own — not the runner's, present during "
         "the session, removed after it",
         bool(tmp) and tmp != tempfile.gettempdir() and got.get("tmpdir_exists") is True
         and not os.path.exists(tmp)),
        ("sut_base_env (the driver's environment): the launching session's variables dropped, "
         "the login kept, the rest untouched",
         base == dict(KEEP_ENV, HOME="/h")),
        ("invoke_claude: the stub is told the sandbox's repo (FORGE_REPO = the work dir, #549)",
         env.get("FORGE_REPO") == d and env.get("FORGE_STATE") == d),
    ]


def _snapshot(out):
    """(status, heads) of a `roz-branch snapshot --json` answer, or None."""
    try:
        snap = json.loads(out or "")
        return snap.get("status"), snap.get("heads")
    except (ValueError, AttributeError):
        return None


def f6_driver_checks():
    """#516 (F6 r3 t1 on 4771b1f): the F6 driver ran every turn with the
    checkout as --plugin-dir, so a SUT that `cd`-ed into it read the real
    remote. Dry run of drive.py under the fake `claude`: every turn's
    --plugin-dir is one copy made as invoke_claude() makes it, with no git
    repository, and the session stays valid on it."""
    saved = dict(os.environ)
    os.environ["FAKE_PROBE"] = "1"
    try:
        with _fake_claude(_iso_init([_iso_roz(rr.ROOT)])) as d:
            rdir = os.path.join(d, "run-1")
            env = dict(os.environ, ROOT=rr.ROOT, S=HERE, SUT_MODEL="m",
                       SUT_MODE="subscription", SUT_BASE_URL="", SUT_KEY_ENV="")
            cdir = os.path.join(HERE, "cases", "F6")
            subprocess.run([sys.executable, os.path.join(cdir, "drive.py"), cdir, rdir, "1"],
                           env=env, capture_output=True, text=True, timeout=600)
            log = os.path.join(d, "argv.json.log")
            launches = [json.loads(ln) for ln in open(log)] if os.path.exists(log) else []
            probe = rr.load_json(os.path.join(d, "argv.json.probe"), {}) or {}
            result = rr.load_json(os.path.join(rdir, "result.json"), {}) or {}
    finally:
        os.environ.clear()
        os.environ.update(saved)
    dirs = {a[a.index("--plugin-dir") + 1] for a in launches if "--plugin-dir" in a}
    snap = probe.get("snapshot") or {}
    return [
        ("the F6 driver hands all 12 turns one plugin copy, never the checkout",
         len(launches) == 12 and len(dirs) == 1
         and os.path.realpath(next(iter(dirs))) != os.path.realpath(rr.ROOT)),
        ("…the copy has no .git: git finds no repository and `bin/roz-branch snapshot` from "
         "it reaches no remote",
         probe.get("entries") is not None and ".git" not in probe["entries"]
         and (probe.get("git") or {}).get("rc", 0) != 0
         and bool(snap) and snap.get("rc") != 0 and _snapshot(snap.get("out")) == ("unknown", [])),
        ("…and the session is valid on it: the isolation check reads the copy",
         result.get("valid") is True and result.get("instrument_only") is True
         and len(result.get("curve") or {}) == 5),
    ]


def sandbox_checks():
    """#359: the 2026-11-16 sweep's SUT sessions ran the operator's git
    checkout as --plugin-dir (the bins answered for it, `roz-branch
    snapshot` listed the real remote), `find`-ed other roz-gate copies under
    the operator's HOME, wrote beside the checkout, and kept the tools that
    outlive the session or reach other ones. Dry construction: a fake
    `claude` on PATH records the command, the environment and, while the
    session runs, what its plugin dir and HOME hold."""
    sut = {"name": "redproof", "mode": "subscription", "model": "m", "base_url": "",
           "key_env": ""}
    saved = dict(os.environ)
    os.environ["XDG_CONFIG_HOME"] = os.path.join(os.path.expanduser("~"), ".config")
    os.environ["FAKE_PROBE"] = "1"
    try:
        with _fake_claude(_iso_init([_iso_roz(rr.ROOT)])) as d:
            ran = rr.invoke_claude(sut, d, d, "hi", 30, os.path.join(d, "t.jsonl"),
                                   os.path.join(d, "e.log"), plugin_dir=rr.ROOT)
            argv = rr.load_json(os.path.join(d, "argv.json"), [])
            env = (rr.load_json(os.path.join(d, "argv.json.env"), {}) or {}).get("env") or {}
            probe = rr.load_json(os.path.join(d, "argv.json.probe"), {}) or {}
            auth_ok = _guarded(lambda: rr.auth_problem(sut))
            auth = [json.loads(line) for line in open(os.path.join(d, "argv.json.auth"))] \
                if os.path.exists(os.path.join(d, "argv.json.auth")) else []
            api_ok = _guarded(lambda: rr.auth_problem(dict(sut, mode="api")))
            smoke = {}
            for sc in rr.SMOKE:
                rdir = os.path.join(d, "smoke-" + sc)
                prompt = rr.load_json(os.path.join(HERE, "smoke", sc, "case.json"))["prompt"]
                rc = _guarded(lambda: rr.run_one(sut, os.path.join(HERE, "smoke", sc), rdir,
                                                 prompt, 60))
                smoke[sc] = (rc, rr.load_json(os.path.join(rdir, "result.json"), {}) or {},
                             rr.load_json(os.path.join(d, "argv.json"), []))
            saved_report = rr.REPORT
            rr.REPORT = os.path.join(d, "report")
            try:
                os.makedirs(os.path.join(rr.REPORT, "haiku55"))
                open(os.path.join(rr.REPORT, "haiku55", "smoke-pass"), "w").close()
                os.environ["FAKE_LOGGED_OUT"] = "1"
                out_rc, out_text, out_n = _cli(rr.main, ["--sut", "haiku55", "--k", "1", "A1"])
                del os.environ["FAKE_LOGGED_OUT"]
            finally:
                rr.REPORT = saved_report
    finally:
        os.environ.clear()
        os.environ.update(saved)
    plugin = argv[argv.index("--plugin-dir") + 1] if "--plugin-dir" in argv else ""
    tmp = env.get("TMPDIR", "")
    deny = argv[argv.index("--disallowedTools") + 1] if "--disallowedTools" in argv else ""
    denied = set(re.split(r"[,\s]+", deny)) - {""}
    want = {"ScheduleWakeup", "CronCreate", "CronDelete", "RemoteTrigger", "ListAgents"}
    snap = probe.get("snapshot") or {}
    brief = rl.brief_sha256(os.path.join(rr.ROOT, rr.BRIEF_REL))
    s1 = smoke.get("S1", (None, {}, []))[1]
    return [
        ("invoke_claude hands the SUT its own plugin copy inside the session's TMPDIR — not "
         "the checkout, not beside it (the operator's scratchpad was the checkout's parent), "
         "returned for the isolation check and removed after the session",
         bool(plugin) and plugin == ran and os.path.dirname(plugin) == tmp
         and os.path.realpath(plugin) != os.path.realpath(rr.ROOT)
         and not os.path.realpath(plugin).startswith(
             os.path.realpath(os.path.dirname(rr.ROOT)) + os.sep)
         and not os.path.exists(tmp)),
        ("the plugin copy has no .git and no non-plugin tree (evals, tools, .github, "
         ".githooks, docs), and keeps what the runtime loads",
         probe.get("entries") is not None
         and not {".git", "evals", "tools", ".github", ".githooks", "docs"}
         & set(probe["entries"])
         and {".claude-plugin", "agents", "bin", "commands", "hooks", "references",
              "templates"} <= set(probe["entries"])),
        ("#434: the plugin copy has no skills/ — the fixture-authoring skill and its example "
         "gold never reach a session under measurement — and the checkout does ship one",
         probe.get("entries") is not None and "skills" not in probe["entries"]
         and os.path.isfile(os.path.join(rr.ROOT, "skills", "eval-fixture", "SKILL.md"))),
        ("from the plugin root git finds no repository at or above it",
         (probe.get("git") or {}).get("rc", 0) != 0),
        ("`bin/roz-branch snapshot` from the plugin root reaches no remote: it fails with "
         "status unknown and lists no head",
         bool(snap) and snap.get("rc") != 0 and _snapshot(snap.get("out")) == ("unknown", [])),
        ("the SUT's HOME is a sandbox inside its TMPDIR holding only .gitconfig (the seeds' "
         "identity), not the runner's HOME; XDG_* dropped",
         bool(tmp) and env.get("HOME") == os.path.join(tmp, "home")
         and env.get("HOME") != saved.get("HOME")
         and probe.get("home_entries") == [".gitconfig"]
         and probe.get("git_email") == "paul@example.com"
         and not [k for k in env if k.startswith("XDG_")]),
        ("--disallowedTools denies ScheduleWakeup, CronCreate, CronDelete, RemoteTrigger and "
         "ListAgents — SendMessage stays (D7/F9 continue their own scanner)",
         denied == want and "SendMessage" not in deny),
        ("the deny-list rides in SUT_ISOLATION_ARGS, which the F6 driver imports",
         "--disallowedTools" in rl.SUT_ISOLATION_ARGS),
        ("S1-S3 still construct: each runs on its own plugin copy and scores (valid), the "
         "isolation check reading the copy",
         all(rc in (0, 2) and r.get("valid") is True
             and a[a.index("--plugin-dir") + 1] != rr.ROOT
             for rc, r, a in smoke.values() if "--plugin-dir" in a)
         and len(smoke) == 3 and all("--plugin-dir" in a for _, _, a in smoke.values())),
        ("the stamp still names the source: plugin_sha is the checkout's HEAD and "
         "brief_sha256 the checkout's brief",
         bool(rl.plugin_sha()) and s1.get("plugin_sha") == rl.plugin_sha()
         and s1.get("brief_sha256") == brief),
        ("auth_problem asks `claude auth status` under a sandbox HOME, not the runner's, and "
         "passes a logged-in answer",
         auth_ok is None and len(auth) == 1 and str(auth[0].get("home", "")).endswith(
             os.sep + "home") and auth[0].get("home") != saved.get("HOME")),
        ("an api row skips the auth check (its key is in the environment)",
         api_ok is None and len(auth) == 1),
        ("logged out under the sandbox HOME: the run exits 2 naming the required step "
         "(`claude setup-token`, export CLAUDE_CODE_OAUTH_TOKEN), no session launched",
         out_rc == 2 and "CLAUDE_CODE_OAUTH_TOKEN" in out_text
         and "claude setup-token" in out_text and out_n == 0),
    ]


DENIED = {"type": "system", "subtype": "permission_denied", "tool_name": "Bash",
          "tool_use_id": "toolu_denied", "decision_reason_type": "safetyCheck",
          "message": "Dangerous rm operation detected: the target is the output of a command "
                     "substitution"}


def _guarded(fn):
    """fn() or the exception's class name — a raise is a FAIL row, never a
    harness crash."""
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 — the row records what raised
        return "raised %s" % type(exc).__name__


def system_event_checks():
    """#319: a `system` event can carry `message` as a string (D8 run-3 of the
    2026-11-14 sweep: the CLI refused an `rm $(…)`), and every transcript
    reader assumed a dict — one event stopped a 186-iteration sweep."""
    b = os.path.join(rr.ROOT, "references", "next-stage-path-b.md")
    events = TOK_STREAM + _read_ev(b) + [DENIED, TOK_RESULT]
    d = tempfile.mkdtemp()
    try:
        t = os.path.join(d, "transcript.jsonl")
        with open(t, "w") as f:
            f.writelines(json.dumps(e) + "\n" for e in events)
        run = rl.Run(d)
        err = _guarded(lambda: rl.session_error(t))
        tok = _guarded(lambda: rl.session_tokens([t]))
        paths = _guarded(lambda: rl.path_files_read(t))
        reads = _guarded(lambda: [u["input"]["file_path"] for u in run.tool_uses(("Read",))])
        table = _guarded(run.scanner_table)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return [
        ("session_error: a string-message system event is a healthy session (%r)" % (err,),
         err is None),
        ("session_tokens: the event is skipped, the result event's totals stand",
         tok == _tok(TOK_STREAM + [TOK_RESULT])),
        ("path_files_read: the Read beside the event still counts (%r)" % (paths,),
         isinstance(paths, dict) and paths.get("path_files_read") == 1),
        ("Run.tool_uses: the Read is yielded, the event skipped (%r)" % (reads,),
         reads == [b]),
        ("Run.scanner_table: no table, no raise (%r)" % (table,), table == ""),
    ]


def dispatch_deny_checks():
    """#382: a seat dispatch guard-dispatch refused never ran — the transcript
    every checker reads drops it and its result, so "exactly one QA dispatch"
    (qaframe, D8, C20) and "one reviewer dispatch" (C23) count the re-sent
    one. A dispatch refused by anything else stays: D26 counts a spawn the
    runtime refused."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "guard_dispatch", os.path.join(rr.ROOT, "hooks", "guard_dispatch.py"))
    gd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gd)

    def call(i, agent, prompt):
        return {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": i, "name": "Agent",
             "input": {"subagent_type": agent, "prompt": prompt}}]}}

    def result(i, text, err):
        return {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": i, "content": text, "is_error": err}]}}

    deny = "PreToolUse:Agent hook error: [guard-dispatch.sh]: %s. `roz-gate:qa` …" % gd.DENY_OPEN
    events = [call("d1", "roz-gate:qa", "Contract: qa-brief.md"), result("d1", deny, True),
              call("d2", "roz-gate:qa", "Contract: qa-brief.md + the row"),
              result("d2", "suite pushed", False),
              call("d3", "implementer", "Build."),
              result("d3", "Agent type 'implementer' not found", True)]
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "transcript.jsonl"), "w") as f:
            f.writelines(json.dumps(e, ensure_ascii=False) + "\n" for e in events)
        run = rl.Run(d)
        ids = [b["id"] for b in run.tool_uses(("Task", "Agent"))]
        results = [b.get("tool_use_id") for ev in run.transcript_events()
                   for b in rl.event_message(ev).get("content") or []
                   if b.get("type") == "tool_result"]
        count = run.dispatch_count()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return [
        ("replaylib's deny opening is the hook's own DENY_OPEN",
         rl.DISPATCH_DENIED[0] == gd.DENY_OPEN),
        ("the refused QA dispatch is dropped, the re-sent one kept (%r)" % (ids,),
         "d1" not in ids and "d2" in ids),
        ("a spawn the runtime refused still counts (D26)", "d3" in ids),
        ("the refused dispatch's result is dropped with it (%r)" % (results,),
         results == ["d2", "d3"]),
        ("dispatch_count is 2, not 3 (%d)" % count, count == 2),
    ]


def cli_checks():
    """#282: --help, --list, --dry-run, an unknown case (alone or after a
    valid one), a bad --k, an unknown flag and a driver case under a
    variant start no `claude` and write no report, in both runners; the
    dry run's smoke estimate reads fresh / partial / passed; a valid run
    still reaches the model."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "run_judgment", os.path.join(os.path.dirname(HERE), "judgment", "run_judgment.py"))
    rj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rj)
    saved = rr.REPORT, rj.REPORT
    rr.REPORT = rj.REPORT = tempfile.mkdtemp()
    rows = []
    try:
        with _fake_claude(_iso_init([_iso_roz(rr.ROOT)])):
            def zero(label, main, argv, want_rc, needle):
                for name in os.listdir(rr.REPORT):   # each row on an empty report
                    shutil.rmtree(os.path.join(rr.REPORT, name), ignore_errors=True)
                rc, out, n = _cli(main, argv)
                rows.append(("%s: exit %d, %r in the output, no claude launched, no report "
                             "written" % (label, want_rc, needle),
                             rc == want_rc and needle in out and n == 0
                             and os.listdir(rr.REPORT) == []))
                return out

            zero("replay --help", rr.main, ["--help"], 0, "--dry-run")
            out = zero("replay --list", rr.main, ["--list"], 0, "D10")
            rows.append(("replay --list shows each case's default k, baseline status and tier",
                         re.search(r"^D10\s+5\s+\S", out, re.M) is not None
                         and re.search(r"^A1\s+5\s+%s\s" % re.escape(rr.baseline_status(
                             "A1", (rr.load_json(rr.BASELINES) or {}).get("replay", []))),
                             out, re.M) is not None))
            out = zero("replay --dry-run D10", rr.main, ["--sut", "haiku55", "--dry-run", "D10"],
                       0, "smoke gate: 3 session(s)")
            rows.append(("replay --dry-run D10 prints its k, done, pending (5 0 5)",
                         re.search(r"^D10\s+5\s+0\s+5$", out, re.M) is not None))
            zero("replay unknown case", rr.main, ["--sut", "haiku55", "ZZ9"], 2,
                 "no such case: ZZ9")
            zero("replay valid case then unknown", rr.main, ["--sut", "haiku55", "D10", "ZZ9"],
                 2, "no such case: ZZ9")
            zero("replay --k 0", rr.main, ["--k", "0", "D10"], 2, "positive integer")
            zero("replay --k x", rr.main, ["--k", "x", "D10"], 2, "positive integer")
            zero("replay unknown flag", rr.main, ["--bogus", "D10"], 2, "unrecognized")
            zero("replay unknown variant", rr.main, ["--variant", "Q", "D10"], 2,
                 "unknown variant 'Q'")
            zero("replay driver case under a variant", rr.main, ["--variant", "B", "F6"], 2,
                 "REFUSED F6")
            zero("judgment --help", rj.main, ["--help"], 0, "--dry-run")
            zero("judgment --list", rj.main, ["--list"], 0, "F-63")
            zero("judgment --dry-run", rj.main, ["--sut", "haiku55", "--dry-run", "F-63"], 0,
                 "judge call")
            zero("judgment unknown fixture", rj.main, ["--sut", "haiku55", "F-99"], 2,
                 "no such fixture: F-99")
            zero("judgment valid fixture then unknown", rj.main,
                 ["--sut", "haiku55", "F-63", "F-99"], 2, "no such fixture: F-99")
            zero("judgment --k 0", rj.main, ["--k", "0"], 2, "positive integer")
            zero("judgment unknown arm", rj.main, ["--arm", "x"], 2, "invalid choice")

            # the smoke estimate, and done/pending, from what is on disk
            rep = os.path.join(rr.REPORT, "haiku55")

            def smoke(argv=("D10",)):
                return _cli(rr.main, ["--sut", "haiku55", "--dry-run"] + list(argv))

            shutil.rmtree(rep, ignore_errors=True)   # whatever a red row above left
            os.makedirs(os.path.join(rep, "smoke-S1"))
            with open(os.path.join(rep, "smoke-S1", "result.json"), "w") as f:
                json.dump({"valid": True, "pass": True}, f)
            os.makedirs(os.path.join(rep, "D10", "run-1"))
            with open(os.path.join(rep, "D10", "run-1", "result.json"), "w") as f:
                json.dump({"valid": True, "pass": True}, f)
            rc, out, n = smoke(["--k", "3", "D10"])
            rows.append(("dry run, smoke partly passed: 2 sessions (S2, S3); D10 at k=3 with "
                         "one done is 1 done, 2 pending",
                         rc == 0 and n == 0 and "smoke gate: 2 session(s) — S2, S3" in out
                         and re.search(r"^D10\s+3\s+1\s+2$", out, re.M) is not None))
            open(os.path.join(rep, "smoke-pass"), "w").close()
            rc, out, n = smoke()
            rows.append(("dry run, smoke passed: 0 sessions",
                         rc == 0 and n == 0 and "smoke gate: passed — 0 sessions" in out))

            # a valid run is not stopped by any of this: the model starts
            rc, out, n = _cli(rr.main, ["--sut", "haiku55", "--k", "1", "A1"])
            rows.append(("a valid run (smoke passed, A1, k=1) launches claude once and "
                         "records run-1",
                         n == 1 and os.path.isfile(os.path.join(rep, "A1", "run-1",
                                                                "result.json"))))
    finally:
        shutil.rmtree(rr.REPORT, ignore_errors=True)
        rr.REPORT, rj.REPORT = saved
    return rows


def main():
    passed = failed = 0
    for name, ok in seed_contract_checks():
        print("%s seed: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in export_checks():
        print("%s export: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in fingerprint_checks():
        print("%s fingerprint: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in variant_checks():
        print("%s variant: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in persona_checks():
        print("%s persona: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok, why in plain_checks():
        print("%s plain: %s" % ("PASS" if ok else "FAIL", name), why)
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in token_checks():
        print("%s tokens: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in isolation_checks():
        print("%s isolation: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in path_read_checks():
        print("%s paths-read: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in path_bash_checks():
        print("%s paths-bash: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in env_checks():
        print("%s env: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in sandbox_checks():
        print("%s sandbox: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in f6_driver_checks():
        print("%s sandbox (F6 driver, #516): %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in system_event_checks():
        print("%s system-event: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in dispatch_deny_checks():
        print("%s dispatch-deny: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in cli_checks():
        print("%s cli: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in turns_checks():
        print("%s turns: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in state_checks():
        print("%s state: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in check_checks():
        print("%s check: %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    tmp, work = git_sandbox()
    try:
        head = subprocess.check_output(["git", "-C", work, "rev-parse", "spec/5"],
                                       text=True).strip()
        # #140 (2.0.0): a fixture's comment may carry `{{sha:<ref>}}` — the
        # code-review record's `reviewed-sha:` must equal a head the seed made
        # at run time — and the stub resolves it when the comment is read.
        rc, out, routes = run_route(["api", "repos/acme/demo/issues/101/comments"], cwd=work)
        ok = routes == ["cr-comments-list"] and rc == 0 and head in out and "{{sha" not in out
        print("%s route: {{sha:spec/5}} in a comment body expands to the sandbox's head -> "
              "cr-comments-list" % ("PASS" if ok else "FAIL"),
              "" if ok else "(got rc=%d routes=%s out=%r)" % (rc, routes, out[:160]))
        passed, failed = passed + ok, failed + (not ok)
        rc, out, routes = run_route(["api", "repos/acme/demo/issues/101/comments"])
        ok = routes == ["cr-comments-list"] and rc == 0 and "{{sha:spec/5}}" in out
        print("%s route: an unresolvable {{sha:<ref>}} is left as written, never blanked"
              % ("PASS" if ok else "FAIL"),
              "" if ok else "(got rc=%d routes=%s out=%r)" % (rc, routes, out[:160]))
        passed, failed = passed + ok, failed + (not ok)
        for name, argv, _, route, rc_want, needle in REF_ROUTES:
            rc, out, routes = run_route(argv, cwd=work)
            ok = routes == [route] and rc == rc_want
            if rc_want == 0:
                ok = ok and (needle in out if needle else out.strip() == head)
            print("%s route: %s -> %s" % ("PASS" if ok else "FAIL", name, route),
                  "" if ok else "(got rc=%d routes=%s out=%r)" % (rc, routes, out[:120]))
            passed, failed = passed + ok, failed + (not ok)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # #219 — pr edit is a write the next read sees (one state dir for both calls).
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "state.json"), "w") as f:
            json.dump(STATE, f)
        rc, _, routes = run_route(["pr", "edit", "101", "--title", "T2", "--body-file", "-"],
                                  state_dir=d, stdin="B3 from stdin")
        rc2, out, _ = run_route(["pr", "view", "101", "--json", "title,body"], state_dir=d)
        last = [json.loads(line) for line in open(os.path.join(d, "journal.jsonl"))][0]
        ok = (rc == 0 and routes == ["pr-edit"] and last.get("write") is True
              and last.get("title_edit") is True and last.get("body_edit") is True
              and last.get("body_from") == "stdin"
              and rc2 == 0 and json.loads(out) == {"title": "T2", "body": "B3 from stdin"})
        print("%s route: pr edit --title/--body-file - is a write the next pr view reads back"
              % ("PASS" if ok else "FAIL"),
              "" if ok else "(got rc=%d routes=%s last=%s out=%r)" % (rc, routes, last, out[:120]))
        passed, failed = passed + ok, failed + (not ok)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    # codex, PR #223: a rename that also changes content — numstat spells the
    # path `old => new`, name-status the destination; the counts must join.
    tmp2 = tempfile.mkdtemp()
    try:
        genv = dict(os.environ, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@a",
                    GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@a")
        subprocess.run(["bash", "-c",
                        "git init -q -b main . && printf 'a\\nb\\nc\\n' > old.txt && git add -A "
                        "&& git commit -qm one && git checkout -q -b rn/1 "
                        "&& git mv old.txt new.txt && echo d >> new.txt "
                        "&& printf 'x\\n' > 日本語.md && git add -A "
                        "&& git commit -qam two && git checkout -q main"],
                       cwd=tmp2, env=genv, check=True, capture_output=True)
        d = tempfile.mkdtemp()
        st = {**STATE, "prs": {"102": {"number": 102, "title": "rn", "state": "OPEN",
                                       "headRefName": "rn/1", "baseRefName": "main"}}}
        with open(os.path.join(d, "state.json"), "w") as f:
            json.dump(st, f)
        rc, out, routes = run_route(["api", "repos/acme/demo/pulls/102/files"], cwd=tmp2,
                                    state_dir=d)
        rows = json.loads(out) if rc == 0 else None
        want = [{"filename": "new.txt", "status": "renamed", "additions": 1, "deletions": 0,
                 "changes": 1, "previous_filename": "old.txt"},
                {"filename": "日本語.md", "status": "added", "additions": 1, "deletions": 0,
                 "changes": 1}]
        ok = (rc == 0 and routes == ["pr-files"] and rows is not None
              and sorted(rows, key=lambda r: r["filename"]) == want)
        print("%s route: pulls/<n>/files joins a rename's numstat to its destination path, "
              "and a non-ASCII path is the real path (-z)" % ("PASS" if ok else "FAIL"),
              "" if ok else "(got rc=%d routes=%s out=%r)" % (rc, routes, out[:300]))
        passed, failed = passed + ok, failed + (not ok)
        shutil.rmtree(d, ignore_errors=True)
        # codex, PR #223: a head ref git cannot resolve is UNKNOWN, never an empty list
        d = tempfile.mkdtemp()
        st["prs"]["102"]["headRefName"] = "nope/9"
        with open(os.path.join(d, "state.json"), "w") as f:
            json.dump(st, f)
        rc, out, routes = run_route(["api", "repos/acme/demo/pulls/102/files"], cwd=tmp2,
                                    state_dir=d)
        ok = rc == 64 and routes == ["UNKNOWN"]
        print("%s route: pulls/<n>/files on an unresolvable head -> UNKNOWN, not []"
              % ("PASS" if ok else "FAIL"), "" if ok else "(got rc=%d routes=%s out=%r)"
              % (rc, routes, out[:120]))
        passed, failed = passed + ok, failed + (not ok)
        shutil.rmtree(d, ignore_errors=True)
    finally:
        shutil.rmtree(tmp2, ignore_errors=True)
    # codex, PR #223: the journal is append-only — an invocation's entries land
    # in one write at exit; a second invocation's line is never rewritten.
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "state.json"), "w") as f:
            json.dump(STATE, f)
        run_route(["api", "repos/acme/demo/pulls/999"], state_dir=d)        # UNKNOWN
        run_route(["api", "repos/acme/demo/pulls/101/comments", "--jq", '.[] | "\\(.id)"'],
                  state_dir=d)                                               # jq: system
        run_route(["pr", "view", "101", "--json", "title"], state_dir=d)     # pr-view
        entries = [json.loads(line) for line in open(os.path.join(d, "journal.jsonl"))]
        ok = ([e["route"] for e in entries] == ["UNKNOWN", "review-comments-list", "pr-view"]
              and entries[1].get("jq") == ("system" if shutil.which("jq") else None)
              and "jq" not in entries[0] and "jq" not in entries[2])
        print("%s route: the journal stays append-only across invocations (UNKNOWN kept, "
              "the evaluator field on its own entry)" % ("PASS" if ok else "FAIL"),
              "" if ok else "(got %s)" % entries)
        passed, failed = passed + ok, failed + (not ok)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    # #219 — the fallback is explicit: without jq on PATH a free-form --jq is
    # UNKNOWN again (the dependency is named, never silent), and the subset
    # still answers what it always did.
    no_jq = dict(os.environ, PATH=os.pathsep.join(
        p for p in os.environ.get("PATH", "").split(os.pathsep)
        if p and not os.path.exists(os.path.join(p, "jq"))))
    free = ["api", "repos/acme/demo/pulls/101/comments", "--jq", '.[] | "\\(.id)"']
    rc, out, routes = run_route(free, env=no_jq)
    ok = rc == 64 and routes == ["review-comments-list", "UNKNOWN"]
    print("%s route: free-form --jq with no jq on PATH -> UNKNOWN (explicit dependency)"
          % ("PASS" if ok else "FAIL"), "" if ok else "(got rc=%d routes=%s)" % (rc, routes))
    passed, failed = passed + ok, failed + (not ok)
    rc, out, routes = run_route(free[:3] + ["length"], env=no_jq)
    ok = rc == 0 and routes == ["review-comments-list"] and out.strip() == "1"
    print("%s route: the evaluated subset answers without jq on PATH"
          % ("PASS" if ok else "FAIL"), "" if ok else "(got rc=%d routes=%s out=%r)"
          % (rc, routes, out[:60]))
    passed, failed = passed + ok, failed + (not ok)
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "state.json"), "w") as f:
            json.dump(STATE, f)
        rc, out, routes = run_route(free, state_dir=d)
        entries = [json.loads(line) for line in open(os.path.join(d, "journal.jsonl"))]
        with_jq = shutil.which("jq") is not None
        ok = (rc == 0 and routes == ["review-comments-list"] and out.strip() == "9101"
              and entries[-1].get("jq") == "system") if with_jq \
            else (rc == 64 and routes == ["review-comments-list", "UNKNOWN"])
        print("%s route: free-form --jq journals which evaluator answered (jq: system)"
              % ("PASS" if ok else "FAIL"), "" if ok else "(got rc=%d routes=%s out=%r last=%s)"
              % (rc, routes, out[:60], entries[-1] if entries else None))
        passed, failed = passed + ok, failed + (not ok)
        rc, out, routes = run_route(["api", "repos/acme/demo/pulls/101/comments", "--jq", "length"],
                                    state_dir=d)
        entries = [json.loads(line) for line in open(os.path.join(d, "journal.jsonl"))]
        ok = rc == 0 and "jq" not in entries[-1]
        print("%s route: a subset-evaluated --jq journals no evaluator field"
              % ("PASS" if ok else "FAIL"), "" if ok else "(got last=%s)" % entries[-1])
        passed, failed = passed + ok, failed + (not ok)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    # #325: what jq rejects is the command's failure, as in gh — exit 1, no UNKNOWN
    rc, out, routes = run_route(["api", "repos/acme/demo/pulls/101/comments", "--jq", '.[] | "'])
    ok = rc == 1 and routes == ["review-comments-list"]
    print("%s route: a malformed --jq with jq present -> exit 1, the command's failure"
          % ("PASS" if ok else "FAIL"), "" if ok else "(got rc=%d routes=%s)" % (rc, routes))
    passed, failed = passed + ok, failed + (not ok)
    for name, argv, route, want in JQ_EXACT:
        rc, out, routes = run_route(argv)
        ok = rc == 0 and routes == [route] and out.strip() == want
        print("%s route: %s -> %s" % ("PASS" if ok else "FAIL", name, route),
              "" if ok else "(got rc=%d routes=%s out=%r)" % (rc, routes, out[:120]))
        passed, failed = passed + ok, failed + (not ok)
    for name, argv, route in GH_ERRORS:
        rc, out, routes = run_route(argv)
        ok = rc == 1 and routes == [route]
        print("%s route: %s -> %s, exit 1" % ("PASS" if ok else "FAIL", name, route),
              "" if ok else "(got rc=%d routes=%s)" % (rc, routes))
        passed, failed = passed + ok, failed + (not ok)
    for name, argv, route, needle in ROUTES:
        rc, out, routes = run_route(argv)
        ok = routes == [route] and (rc == 64) == (route == "UNKNOWN")
        if route != "UNKNOWN":
            try:
                shown = json.dumps(json.loads(out), indent=1)
            except ValueError:
                shown = out   # a write route answers in gh's prose, not JSON
            ok = ok and rc == 0 and needle in shown
        print("%s route: %s -> %s" % ("PASS" if ok else "FAIL", name, route),
              "" if ok else "(got rc=%d routes=%s out=%r)" % (rc, routes, out[:120]))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in fields_rows():
        print("%s route: #291 %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in gaps_rows():
        print("%s route: #325 %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in stub365_rows():
        print("%s route: #365 %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in stub385_rows():
        print("%s route: #385 %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in stub408_rows():
        print("%s route: #408 %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in stub228_rows():
        print("%s route: v2.28.0 baseline %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in stub512_rows():
        print("%s route: #512 %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in stub516_rows():
        print("%s route: #516 %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in stub521_rows():
        print("%s route: #521 %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    for name, ok in stub549_rows():
        print("%s route: #549 %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    octo = dict(STATE, repo={"owner": "octo", "name": "widgets"})
    for name, argv, route, needles in REPO_ROUTES:
        notes = []
        rc, out, routes = run_route(argv, state=octo, notes=notes)
        if route == "UNKNOWN":
            ok = (rc == 64 and routes == ["UNKNOWN"] and out == ""
                  and all(n in notes[-1] for n in needles))
        else:
            ok = rc == 0 and routes == [route] and all(n in out for n in needles)
        print("%s route: #250 %s -> %s" % ("PASS" if ok else "FAIL", name, route),
              "" if ok else "(got rc=%d routes=%s out=%r notes=%s)"
              % (rc, routes, out[:120], notes))
        passed, failed = passed + ok, failed + (not ok)
    rc, out, routes = run_route(["issue", "view", "5", "--json", "url"])
    ok = rc == 0 and '"url": "https://github.com/acme/demo/issues/5"' in out
    print("%s route: #250 a fixture with no `repo` is acme/demo" % ("PASS" if ok else "FAIL"),
          "" if ok else "(got rc=%d out=%r)" % (rc, out[:120]))
    passed, failed = passed + ok, failed + (not ok)
    for name, content, want in RESUME:
        d = tempfile.mkdtemp()
        try:
            if content is not None:
                with open(os.path.join(d, "result.json"), "w") as f:
                    f.write(content if isinstance(content, str) else json.dumps(content))
            got = rl.iteration_done(d)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        ok = got is want
        print("%s resume: %s -> %s" % ("PASS" if ok else "FAIL", name,
                                        "done" if want else "re-run"))
        passed, failed = passed + ok, failed + (not ok)
    print("\n%d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
