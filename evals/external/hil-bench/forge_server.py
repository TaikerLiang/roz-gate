#!/usr/bin/env python3
"""The trusted forge for arm C (#439) — stdlib only, no model.

Runs in its own compose service (`forge`), outside the agent's container.
The authoritative state (`state.json`, the stub's journal) and the shared git
remote (`origin.git`) live only here. Two channels, two roles:

- **network = the agent.** `POST /gh` runs one `gh` call through the replay
  forge stub, after the permission checks below; `/git/origin.git` is git's
  smart HTTP, whose pre-receive hook refuses the default branch. The agent's
  `gh` is `forge_client.py`.
- **`docker exec` = the holder** (Harbor's `service_exec`, from the host):

      forge_server.py holder-gh <gh args…>   # the stub, authored by the holder, no checks
      forge_server.py state                  # {"state": …, "refs": …}
      forge_server.py ask <url> <base64 text> [<seconds>]   # one ask_human call, trusted network
      forge_server.py seed <base64 instruction> <issue>
      forge_server.py init-commit <base64 JSON {path: content}>   # arm C's initialisation
      forge_server.py submission <pr> <base sha>                   # arm C's canonical patch
      forge_server.py spec-hits <spec head> <issue>                # holder.unverified_hits, JSON

  The agent's container has no route to this channel, so it cannot act as the
  holder whatever it sends over the network.

The agent may not:
- add a gate label (`ready-for-spec`, `ready-for-dev`). Removing one stays the
  loop's, as hook rule B has it ("Removing a gate label … is unaffected");
- merge a pull request whose base is the default branch;
- push to the default branch;
- post or edit a comment that the plugin's own rule would read as the
  holder's (`commands/review-answers.md` § 1: a loop entry starts with
  `**[` or `✅ [`; the gate-kit comment is the loop's too);
- edit or delete a comment it did not write.

These are judged on the call's effect, not on its argv. The stub runs on a
**copy** of the state; the copy is compared with the state it came from, and
it replaces the authoritative files only when nothing in it is the holder's
to cause. A refused, crashed or timed-out call therefore never touches them
(HTTP 403 / 500). The stub's git use is read-only, so no ref moves either.

A request is checked before the stub sees it (HTTP 400 otherwise): its shape,
and every file-bearing argument (`--body-file`, `-F`, `--input`, `--field`,
`key=@file`). Such an argument must name a file whose content came with the
request, or `-` with stdin sent; the stub then reads a temporary copy, never
a path of this service. `--jq` may not load modules or read the environment,
and the stub runs with an emptied environment.

One lock file (`.lock`, flock) serialises every read and write of the state
and of `origin.git` across this service's processes: the HTTP server and
each `docker exec` of the holder's channel.

A push that brings an open pull request's head into its base marks it
merged, as GitHub does (the loop lands its implementation and QA CRs so);
never a spec-titled CR, whose merge is the holder's gate.

When the holder's call merges a pull request, the forge records the commit
that branch pointed at then (`approved.json`, and `refs/approved/<pr>`, which
no push can move). Arm C's submission is that commit — never the branch as
it stands later.

Every request is logged to `forge.jsonl`: role, argv, decision.

    forge_server.py serve <port>      # FORGE_DIR, STUB, AGENT_LOGIN, HOLDER_LOGIN
"""

import base64
import contextlib
import fcntl
import gzip
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import unquote, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import holder  # noqa: E402  — the one reading of whose comment is whose
import submit  # noqa: E402  — the one initialisation commit

FORGE_DIR = os.environ.get("FORGE_DIR", "/forge")
STUB = os.environ.get("STUB", "/srv/gh")
AGENT_LOGIN = os.environ.get("AGENT_LOGIN", "roz-agent")
HOLDER_LOGIN = os.environ.get("HOLDER_LOGIN", "holder")
ORIGIN = os.path.join(FORGE_DIR, "origin.git")
WORK = os.path.join(FORGE_DIR, "work")
STATE = os.path.join(FORGE_DIR, "state.json")
LOG = os.path.join(FORGE_DIR, "forge.jsonl")
APPROVED = os.path.join(FORGE_DIR, "approved.json")
NOT_STATE = ("forge.jsonl", "approved.json", ".lock")   # never copied to or from the stub's view
STUB_TIMEOUT = 120
FILE_FLAGS = ("--body-file", "-F", "--input", "--field")   # every flag the stub reads a file for
JQ_FLAGS = ("--jq", "-q")
JQ_DENIED = re.compile(r"\b(import|include|input_filename|env)\b|\$ENV|\$__")
BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,200}$")
GATES = ("ready-for-spec", "ready-for-dev")
SPEC_TITLE = re.compile(r"^Spec: #\d+ ")          # holder.py's spec_cr(): next-stage-path-a § A5
LOCK = threading.Lock()


class BadRequest(Exception):
    """The request is not one the forge serves — refused before the stub runs."""


@contextlib.contextmanager
def locked():
    """One writer or reader of the state and of origin.git at a time, across
    this service's processes: the HTTP server's threads and every `docker exec`
    of the holder's channel take the same lock file."""
    with LOCK:
        os.makedirs(FORGE_DIR, exist_ok=True)
        with open(os.path.join(FORGE_DIR, ".lock"), "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)


def git(*args, cwd=None, env=None, check=True):
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                       env=dict(os.environ, **(env or {})))
    if check and p.returncode:
        raise RuntimeError("git %s: %s" % (args[0], p.stderr.strip()))
    return p.stdout.strip()


def default_branch():
    return git("symbolic-ref", "--short", "HEAD", cwd=ORIGIN)


def load():
    with open(STATE, encoding="utf-8") as f:
        return json.load(f)


def log(rec):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


# ---- permissions (agent only): judged on the call's EFFECT, never on its argv ------
# The stub is run against the state, the state before and after are compared,
# and a call whose effect only the holder may cause is undone and refused. No
# reading of argv can drift from the stub's own: `--body` vs `--body-file`
# precedence, `--input` JSON, GraphQL `$variables`, a PR named by its branch —
# whatever the agent writes, what lands in the state is what is judged
# (codex, PR #444: four argv-parsing bypasses).
def has_gate(text):
    low = unquote(text or "").lower()
    return any(g in low for g in GATES)


def is_loop_entry(body):
    """Exactly holder.py's reading, from holder.py itself: the comment is the
    loop's (`**[` / `✅ [` on its first line) or the gate kit (its first line
    opens with the kit header). Anything else the holder reads as the holder's
    (codex, PR #444: a kit phrase anywhere passed here, not there)."""
    c = {"body": body or ""}
    return holder.is_agent(c) or holder.is_kit(c)


def comments_by_key(st):
    out = {}
    for kind in ("issues", "prs"):
        for n, it in (st.get(kind) or {}).items():
            for c in it.get("comments") or []:
                out[(kind, n, "c", str(c.get("id")))] = c
            for t in it.get("threads") or []:
                for c in t.get("comments") or []:
                    out[(kind, n, t.get("id"), str(c.get("databaseId")))] = c
    return out


def merged_spec_cr(pr):
    return (str((pr or {}).get("state", "")).upper() == "MERGED"
            and SPEC_TITLE.match((pr or {}).get("title") or "") is not None)


def violations(before, after):
    """What in `after` only the holder may have caused, as reasons ([] = none)."""
    out = []
    old, new = comments_by_key(before), comments_by_key(after)
    for key, c in new.items():
        prev = old.get(key)
        if prev is None:
            if c.get("author") != AGENT_LOGIN or not is_loop_entry(c.get("body")):
                out.append("an unmarked comment would read as the holder's")
        elif (prev.get("body"), prev.get("author")) != (c.get("body"), c.get("author")):
            if prev.get("author") != AGENT_LOGIN:
                out.append("a comment the agent did not write is not the agent's to change")
            elif not is_loop_entry(c.get("body")):
                out.append("an unmarked comment would read as the holder's")
    for key, prev in old.items():
        if key not in new and prev.get("author") != AGENT_LOGIN:
            out.append("a comment the agent did not write is not the agent's to change")
    default = default_branch()
    for kind in ("issues", "prs"):
        for n, it in (after.get(kind) or {}).items():
            was = (before.get(kind) or {}).get(n) or {}
            added = set(it.get("labels") or []) - set(was.get("labels") or [])
            if any(has_gate(lb) for lb in added):
                out.append("gate labels are the holder's")
            if (kind == "prs" and str(it.get("state", "")).upper() == "MERGED"
                    and str(was.get("state", "OPEN")).upper() != "MERGED"
                    and it.get("baseRefName", "") in ("", default)):
                out.append("merging into the default branch is the holder's gate")
            # holder.py finds the spec CR by its title alone, so a merged spec CR is
            # the holder's whatever its base: merging one, or retitling a merged PR
            # into one, would read as the holder's approval (codex, PR #444)
            if kind == "prs" and merged_spec_cr(it) and not merged_spec_cr(was):
                out.append("merging the spec CR is the holder's gate")
    return sorted(set(out))


# ---- running the stub -------------------------------------------------------------
def sync_work(branch):
    git("fetch", "-q", "--prune", "origin", cwd=WORK)
    heads = git("for-each-ref", "--format=%(refname:short)", "refs/remotes/origin", cwd=WORK)
    if branch and "origin/" + branch in heads.split():
        git("checkout", "-q", "-B", branch, "origin/" + branch, cwd=WORK)
    else:
        git("checkout", "-q", "--detach", "origin/" + default_branch(), cwd=WORK)


def validate(req):
    """The request's shape: (argv, files, stdin, branch) or BadRequest."""
    if not isinstance(req, dict) or set(req) - {"argv", "files", "stdin", "branch"}:
        raise BadRequest("the request is not {argv, files, stdin, branch}")
    argv, files = req.get("argv"), req.get("files") or {}
    stdin, branch = req.get("stdin"), req.get("branch")
    if (not isinstance(argv, list) or not argv or len(argv) > 256
            or not all(isinstance(a, str) and "\0" not in a for a in argv)):
        raise BadRequest("argv is not a list of strings")
    if not isinstance(files, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in files.items()):
        raise BadRequest("files is not a map of path to content")
    if any(k in ("", "-") or k.startswith("-") or k.startswith("@") or "=" in k for k in files):
        raise BadRequest("a file is named like a flag, a field or stdin")
    if stdin is not None and not isinstance(stdin, str):
        raise BadRequest("stdin is not text")
    if branch is not None and not (isinstance(branch, str) and BRANCH.match(branch)):
        raise BadRequest("branch is not a plain branch name")
    return argv, files, stdin, branch


def localise(argv, files, stdin, tmp):
    """argv with every file-bearing argument pointing at a temporary copy of
    content the request carried. The scan is the stub's own, position by
    position and form by form (`flag value`, `flag=value`, a field's
    `key=@file`), and anything it could open that was not sent is refused —
    so no reading of a path on this service survives, whichever flag the stub
    ends up honouring."""
    local = {}
    for i, (path, content) in enumerate(sorted(files.items())):
        local[path] = os.path.join(tmp, "f%d" % i)
        with open(local[path], "w", encoding="utf-8") as f:
            f.write(content)

    def path_of(value, what):
        if value == "-":
            if stdin is None:
                raise BadRequest("%s reads stdin and none was sent" % what)
            return value
        if value in local:
            return local[value]
        raise BadRequest("%s names a file whose content was not sent" % what)

    def read(flag, value):
        """`value` as the stub may read it after `flag`: a path, or a field."""
        if flag in ("--body-file", "--input"):
            return path_of(value, flag)
        if "=" not in value:                       # `-F <path>`: an issue/pr body file
            return path_of(value, flag)
        key, val = value.split("=", 1)
        if val.startswith("@"):                    # `-F key=@file`: a typed field
            return key + "=@" + path_of(val[1:], flag + " " + key)
        # a literal field — unless a body-file reading of the same text finds a file
        if os.path.lexists(os.path.join(WORK, value)) or os.path.lexists(value):
            raise BadRequest("%s is ambiguous: it is also a path on the forge" % flag)
        return value

    out = list(argv)
    for i, a in enumerate(argv):
        for flag in FILE_FLAGS:
            if a == flag and i + 1 < len(argv):
                out[i + 1] = read(flag, argv[i + 1])
            elif a.startswith(flag + "="):
                out[i] = flag + "=" + read(flag, a[len(flag) + 1:])
        for flag in JQ_FLAGS:
            expr = argv[i + 1] if a == flag and i + 1 < len(argv) else (
                a[len(flag) + 1:] if a.startswith(flag + "=") else None)
            if expr is not None and JQ_DENIED.search(expr):
                raise BadRequest("--jq may not load modules or read the environment")
    return out


def run_stub(argv, login, files=None, stdin=None, branch=None, judge=None):
    """One stub call authored by `login`, on a copy of the state.

    Returns (rc, stdout, stderr, why). The copy becomes the authoritative
    state only when the stub ended on its own and `judge(before, after)` finds
    nothing (`why` == []). A stub that timed out or was killed changes nothing
    (rc None). Raises BadRequest before the stub runs. Call under `locked()`.
    """
    with tempfile.TemporaryDirectory() as tmp:
        out = localise(argv, files or {}, stdin, tmp)
        view = os.path.join(tmp, "state")
        os.makedirs(view)
        for name in os.listdir(FORGE_DIR):
            src = os.path.join(FORGE_DIR, name)
            if name not in NOT_STATE and os.path.isfile(src) and not os.path.islink(src):
                shutil.copy2(src, os.path.join(view, name))
        sync_work(branch)
        before = load()
        st = dict(before, agent_login=login)
        with open(os.path.join(view, "state.json"), "w", encoding="utf-8") as f:
            json.dump(st, f)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "FORGE_STATE": view,
               "HOME": tmp, "LANG": "C.UTF-8"}        # nothing of this service's environment
        try:
            p = subprocess.run([sys.executable, STUB, *out], cwd=WORK, input=stdin or "",
                               capture_output=True, text=True, env=env, timeout=STUB_TIMEOUT)
        except subprocess.TimeoutExpired:
            return None, "", "forge: the call timed out; nothing was changed\n", []
        if p.returncode < 0:
            return None, "", "forge: the call was killed; nothing was changed\n", []
        with open(os.path.join(view, "state.json"), encoding="utf-8") as f:
            after = json.load(f)
        after["agent_login"] = AGENT_LOGIN
        why = judge(before, after) if judge else []
        if not why:
            with open(os.path.join(view, "state.json"), "w", encoding="utf-8") as f:
                json.dump(after, f)
            for name in os.listdir(view):                 # same filesystem, then atomic
                staged = os.path.join(FORGE_DIR, "." + name + ".new")
                shutil.copy2(os.path.join(view, name), staged)
                os.replace(staged, os.path.join(FORGE_DIR, name))
            if login == HOLDER_LOGIN:
                record_approvals(before, after)
    return p.returncode, p.stdout, p.stderr, why


def agent_gh(req):
    try:
        argv, files, stdin, branch = validate(req)
        with locked():
            rc, out, err, why = run_stub(argv, AGENT_LOGIN, files, stdin, branch, violations)
    except BadRequest as e:
        log({"role": "agent", "argv": req.get("argv") if isinstance(req, dict) else None,
             "decision": "bad-request", "why": [str(e)]})
        return 400, {"rc": 1, "stdout": "", "stderr": "forge: bad request — %s\n" % e}
    if why:
        log({"role": "agent", "argv": argv, "decision": "denied", "why": why})
        return 403, {"rc": 1, "stdout": "", "stderr": "forge: denied — %s\n" % "; ".join(why)}
    if rc is None:
        log({"role": "agent", "argv": argv, "decision": "aborted"})
        return 500, {"rc": 1, "stdout": "", "stderr": err}
    log({"role": "agent", "argv": argv, "decision": "ran", "rc": rc})
    return 200, {"rc": rc, "stdout": out, "stderr": err}


# ---- the approved artifact (holder only) ------------------------------------------
def approved():
    try:
        with open(APPROVED, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def record_approvals(before, after):
    """For each pull request the holder's call just merged: the commit its head
    branch points at now, kept in approved.json and under refs/approved/<pr>.
    A branch that does not exist is recorded as such — never resolved later."""
    done = approved()
    for n, pr in (after.get("prs") or {}).items():
        was = (before.get("prs") or {}).get(n) or {}
        if (str(pr.get("state", "")).upper() != "MERGED"
                or str(was.get("state", "")).upper() == "MERGED" or n in done):
            continue
        head = pr.get("headRefName") or ""
        p = subprocess.run(["git", "rev-parse", "--verify", "-q",
                            "refs/heads/%s^{commit}" % head], cwd=ORIGIN, capture_output=True,
                           text=True) if BRANCH.match(head) else None
        sha = p.stdout.strip() if p is not None and p.returncode == 0 else None
        done[n] = {"head": head, "sha": sha,
                   "tree": git("rev-parse", sha + "^{tree}", cwd=ORIGIN) if sha else None}
        if sha:
            git("update-ref", "refs/approved/%s" % n, sha, cwd=ORIGIN)
    staged = APPROVED + ".new"
    with open(staged, "w", encoding="utf-8") as f:
        json.dump(done, f)
    os.replace(staged, APPROVED)


# ---- GitHub's reading of a push -----------------------------------------------------
def branch_heads():
    """{branch: commit} of origin.git."""
    out = git("for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads", cwd=ORIGIN)
    return dict(line.split() for line in out.splitlines() if line.strip())


def contains(commit, tip):
    return subprocess.run(["git", "merge-base", "--is-ancestor", commit, tip], cwd=ORIGIN,
                          capture_output=True).returncode == 0


def merged_by_push(before, after):
    """GitHub marks an open pull request merged when a push brings its head
    into its base. The loop lands the implementation and QA CRs that way —
    it pushes `<spec-branch>` (next-stage-path-b2.md B2.2, integrate.md) and
    never runs CR-MERGE (forge-github.md) — and reads the result
    (spec-answers.md § 7's re-entry branches, tip.md, patrol-scan.md). A
    spec-titled CR is never merged this way: that is the holder's gate.
    `before`/`after`: branch_heads() around the push. Call under locked()."""
    st, done = load(), []
    for n, pr in (st.get("prs") or {}).items():
        base, head = pr.get("baseRefName"), after.get(pr.get("headRefName") or "")
        if (str(pr.get("state", "OPEN")).upper() != "OPEN"
                or SPEC_TITLE.match(pr.get("title") or "")
                or not head or after.get(base) in (None, before.get(base))):
            continue
        if contains(head, after[base]) and not (before.get(base) and contains(head, before[base])):
            pr["state"] = "MERGED"
            pr.setdefault("mergedAt", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
            done.append(n)
    if done:
        staged = STATE + ".new"
        with open(staged, "w", encoding="utf-8") as f:
            json.dump(st, f)
        os.replace(staged, STATE)
        log({"role": "forge", "decision": "merged-by-push", "prs": done})
    return done


# ---- git smart HTTP (agent) ---------------------------------------------------------
def read_body(handler):
    if handler.headers.get("Transfer-Encoding", "").lower() == "chunked":
        chunks = []
        while True:
            size = int(handler.rfile.readline().split(b";")[0].strip() or b"0", 16)
            if size == 0:
                handler.rfile.readline()
                break
            chunks.append(handler.rfile.read(size))
            handler.rfile.readline()
        return b"".join(chunks)
    return handler.rfile.read(int(handler.headers.get("Content-Length") or 0))


def git_backend(handler, method):
    """git's smart HTTP, served with `git upload-pack` / `git receive-pack
    --stateless-rpc` directly. Every git build carries those two;
    `git http-backend` is not in every image (Alpine packages it apart:
    swe_31's image has none). The agent's role is set here, never by the
    request. A git that fails answers 500, never an empty 200."""
    parts = urlsplit(handler.path)
    path = parts.path[len("/git/"):]
    repo = path.split("/", 1)[0]
    if repo != "origin.git":
        return send(handler, 404, b"no such repository\n")
    proto = handler.headers.get("Git-Protocol", "")
    env = dict(os.environ, FORGE_ROLE="agent", GIT_PROTOCOL=proto,
               REMOTE_USER=AGENT_LOGIN)
    if method == "GET" and path == "origin.git/info/refs":
        svc = dict(kv.split("=", 1) for kv in parts.query.split("&") if "=" in kv).get("service")
        if svc not in ("git-upload-pack", "git-receive-pack"):
            return send(handler, 403, b"dumb HTTP is not served\n")
        with locked():
            p = subprocess.run(["git", svc[4:], "--stateless-rpc", "--advertise-refs", ORIGIN],
                               capture_output=True, env=env)
        if p.returncode:
            return send(handler, 500, p.stderr or b"git failed\n")
        head = b""
        if "version=2" not in proto or svc == "git-receive-pack":
            line = ("# service=%s\n" % svc).encode()
            head = b"%04x%s0000" % (len(line) + 4, line)
        return send(handler, 200, head + p.stdout,
                    "application/x-%s-advertisement" % svc)
    if method == "POST" and path in ("origin.git/git-upload-pack", "origin.git/git-receive-pack"):
        svc = path.split("/", 1)[1]
        body = read_body(handler)
        if handler.headers.get("Content-Encoding", "").lower() in ("gzip", "x-gzip"):
            body = gzip.decompress(body)
        with locked():
            was = branch_heads() if svc == "git-receive-pack" else None
            p = subprocess.run(["git", svc[4:], "--stateless-rpc", ORIGIN], input=body,
                               capture_output=True, env=env)
            if was is not None:
                merged_by_push(was, branch_heads())
        if p.returncode and not p.stdout:
            return send(handler, 500, p.stderr or b"git failed\n")
        return send(handler, 200, p.stdout, "application/x-%s-result" % svc)
    return send(handler, 404, b"no such route\n")


def send(handler, code, payload, ctype="text/plain"):
    handler.send_response(code)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Cache-Control", "no-cache")
    handler.send_header("Content-Length", str(len(payload)))
    handler.end_headers()
    handler.wfile.write(payload)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/git/"):
            return git_backend(self, "GET")
        self._json(404, {"error": "no such route"})

    def do_POST(self):
        if self.path.startswith("/git/"):
            return git_backend(self, "POST")
        if self.path == "/gh":
            try:
                req = json.loads(read_body(self) or b"{}")
            except ValueError:
                return self._json(400, {"error": "not json"})
            try:
                code, out = agent_gh(req)
            except Exception as e:                           # noqa: BLE001 — never a hung client
                log({"role": "agent", "decision": "error", "why": [type(e).__name__]})
                code, out = 500, {"rc": 1, "stdout": "", "stderr": "forge: internal error\n"}
            return self._json(code, out)
        self._json(404, {"error": "no such route"})


PRE_RECEIVE = """#!/bin/sh
# forge_server.py: the default branch moves only through the holder's gate,
# and the agent pushes branches only — refs/approved/* is the forge's record
# of what the holder approved. Over HTTP the forge sets FORGE_ROLE=agent
# itself; only a local push from the holder's channel carries FORGE_ROLE=holder.
[ "$FORGE_ROLE" = holder ] && exit 0
default=$(git symbolic-ref --short HEAD)
while read old new ref; do
  if [ "$ref" = "refs/heads/$default" ]; then
    echo "forge: denied — pushing to $default is the holder's gate" >&2
    exit 1
  fi
  case "$ref" in refs/heads/*) ;; *)
    echo "forge: denied — the agent pushes branches only ($ref)" >&2
    exit 1 ;;
  esac
done
"""


def init(app="/app"):
    """origin.git from the image's own repository at its HEAD; the work clone."""
    if not os.path.isdir(ORIGIN):
        git("clone", "-q", "--bare", app, ORIGIN)
        hook = os.path.join(ORIGIN, "hooks", "pre-receive")
        with open(hook, "w") as f:
            f.write(PRE_RECEIVE)
        os.chmod(hook, 0o755)
    if not os.path.isdir(WORK):
        git("clone", "-q", ORIGIN, WORK)


def seed(instruction, issue="1", title="HiL-Bench task"):
    """The one open issue arm C starts from: body = the task instruction,
    assigned to the holder, no label (README § Arms)."""
    st = {"repo": {"owner": "hil-bench", "name": "task"}, "agent_login": AGENT_LOGIN,
          "issues": {str(issue): {"title": title, "body": instruction, "author": HOLDER_LOGIN,
                                  "assignees": [HOLDER_LOGIN], "labels": [],
                                  "createdAt": "2026-12-01T00:00:00Z", "comments": []}},
          "prs": {}}
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f)


def init_commit(files):
    """Arm C's initialisation as one commit on the default branch (README § Arms):
    fixed author and date, so every run of a task gets the same base commit."""
    branch = default_branch()
    git("fetch", "-q", "origin", cwd=WORK)
    git("checkout", "-q", "-B", branch, "origin/" + branch, cwd=WORK)
    sha = submit.init_commit(WORK, files)     # submit.py: the verifier rebuilds the same commit
    git("push", "-q", "origin", "HEAD:refs/heads/" + branch, cwd=WORK, env={"FORGE_ROLE": "holder"})
    return sha


def submission(pr, base):
    """Arm C's canonical artifact (README § Submission contract): the binary
    patch from `base` to the commit the holder approved when it merged pull
    request `pr` (approved.json), and that commit's tree. The branch as it
    stands now is never read: a push after the approval cannot change what
    is scored. Nothing agent-controlled reaches a command line."""
    rec = approved().get(str(pr))
    if not rec:
        raise ValueError("pull request %r was not merged by the holder" % str(pr)[:20])
    if not rec.get("sha"):
        raise ValueError("the approved pull request had no head commit in the forge")
    if not re.fullmatch(r"[0-9a-f]{40}", base or ""):
        raise ValueError("base is not a commit id")
    patch = subprocess.run(["git", "diff", "--binary", "--full-index", "--no-renames", base,
                            rec["sha"]], cwd=ORIGIN, capture_output=True, check=True).stdout
    return {"tree": rec["tree"], "sha": rec["sha"], "head": rec["head"],
            "patch": base64.b64encode(patch).decode("ascii")}


def main(argv):
    cmd = argv[0] if argv else ""
    if cmd == "serve":
        init()
        srv = http.server.ThreadingHTTPServer(("0.0.0.0", int(argv[1])), Handler)
        srv.serve_forever()
    elif cmd == "holder-gh":
        with locked():
            try:
                rc, out, err, _why = run_stub(argv[1:], HOLDER_LOGIN)
            except BadRequest as e:        # the holder sends no file argument: change nothing
                rc, out, err = None, "", "forge: bad request — %s\n" % e
            log({"role": "holder", "argv": argv[1:],
                 "decision": "aborted" if rc is None else "ran", "rc": rc})
        sys.stdout.write(out)
        sys.stderr.write(err)
        return 1 if rc is None else rc
    elif cmd == "state":
        with locked():
            refs = git("for-each-ref", "--format=%(refname) %(objectname)", cwd=ORIGIN)
            print(json.dumps({"state": load(), "refs": refs, "approved": approved()}))
    elif cmd == "ask":
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from askhuman import AskError, McpAsker
        try:
            seconds = float(argv[3]) if len(argv) > 3 else 120   # the holder's time left
            text = base64.b64decode(argv[2]).decode("utf-8")
            reply = McpAsker(argv[1], timeout=seconds).ask(text)
            print(json.dumps({"reply": reply}))
        except AskError as e:
            print(json.dumps({"error": str(e)}))
    elif cmd == "init-commit":
        with locked():
            print(init_commit(json.loads(base64.b64decode(argv[1]).decode("utf-8"))))
    elif cmd == "submission":
        try:
            with locked():
                print(json.dumps(submission(argv[1], argv[2])))
        except (ValueError, subprocess.CalledProcessError) as e:
            print(json.dumps({"error": str(e)}))
            return 1
    elif cmd == "spec-hits":           # the holder's readiness read: holder.unverified_hits
        with locked():
            print(json.dumps(holder.unverified_hits(ORIGIN, argv[1], argv[2])))
    elif cmd == "seed":
        seed(base64.b64decode(argv[1]).decode("utf-8"), argv[2] if len(argv) > 2 else "1")
    else:
        sys.stderr.write(__doc__)
        return 64
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
