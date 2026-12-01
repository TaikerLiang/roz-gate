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
      forge_server.py ask <url> <base64 text># one ask_human call, inside the trusted network
      forge_server.py seed <base64 instruction> <issue>
      forge_server.py init-commit <base64 JSON {path: content}>   # arm C's initialisation
      forge_server.py submission <base64 branch> <base sha>        # arm C's canonical patch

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

These are judged on the call's effect, not on its argv. The stub runs, the
state before and after are compared, and a call whose effect only the holder
may cause is undone: state and journal are restored and HTTP 403 is answered.
Every request is logged to `forge.jsonl`: role, argv, decision.

    forge_server.py serve <port>      # FORGE_DIR, STUB, AGENT_LOGIN, HOLDER_LOGIN
"""

import base64
import gzip
import http.server
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from urllib.parse import unquote, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import holder  # noqa: E402  — the one reading of whose comment is whose

FORGE_DIR = os.environ.get("FORGE_DIR", "/forge")
STUB = os.environ.get("STUB", "/srv/gh")
AGENT_LOGIN = os.environ.get("AGENT_LOGIN", "roz-agent")
HOLDER_LOGIN = os.environ.get("HOLDER_LOGIN", "holder")
ORIGIN = os.path.join(FORGE_DIR, "origin.git")
WORK = os.path.join(FORGE_DIR, "work")
STATE = os.path.join(FORGE_DIR, "state.json")
LOG = os.path.join(FORGE_DIR, "forge.jsonl")
GATES = ("ready-for-spec", "ready-for-dev")
SPEC_TITLE = re.compile(r"^Spec: #\d+ ")          # holder.py's spec_cr(): next-stage-path-a § A5
LOCK = threading.Lock()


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


def run_stub(argv, login, files=None, stdin=None, branch=None):
    """One stub call authored by `login`; file arguments rewritten to local copies."""
    files = files or {}
    with tempfile.TemporaryDirectory() as tmp:
        local = {}
        for i, (path, content) in enumerate(sorted(files.items())):
            local[path] = os.path.join(tmp, "f%d" % i)
            with open(local[path], "w", encoding="utf-8") as f:
                f.write(content)
        out = []
        for a in argv:
            if a in local:
                a = local[a]
            elif "=@" in a and a.split("=@", 1)[1] in local:
                a = a.split("=@", 1)[0] + "=@" + local[a.split("=@", 1)[1]]
            out.append(a)
        sync_work(branch)
        st = load()
        st["agent_login"] = login
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(st, f)
        try:
            p = subprocess.run([sys.executable, STUB, *out], cwd=WORK, input=stdin or "",
                               capture_output=True, text=True,
                               env=dict(os.environ, FORGE_STATE=FORGE_DIR))
        finally:
            st = load()
            st["agent_login"] = AGENT_LOGIN
            with open(STATE, "w", encoding="utf-8") as f:
                json.dump(st, f)
    return p.returncode, p.stdout, p.stderr


def agent_gh(req):
    argv, files, stdin = req.get("argv") or [], req.get("files") or {}, req.get("stdin")
    journal = os.path.join(FORGE_DIR, "journal.jsonl")
    with LOCK:
        before = load()
        saved_state = open(STATE, "rb").read()
        saved_journal = open(journal, "rb").read() if os.path.exists(journal) else None
        rc, out, err = run_stub(argv, AGENT_LOGIN, files, stdin, req.get("branch"))
        why = violations(before, load())
        if why:
            with open(STATE, "wb") as f:
                f.write(saved_state)
            if saved_journal is None:
                if os.path.exists(journal):
                    os.remove(journal)
            else:
                with open(journal, "wb") as f:
                    f.write(saved_journal)
            log({"role": "agent", "argv": argv, "decision": "denied", "why": why})
            return 403, {"rc": 1, "stdout": "", "stderr": "forge: denied — %s\n" % "; ".join(why)}
        log({"role": "agent", "argv": argv, "decision": "ran", "rc": rc})
        return 200, {"rc": rc, "stdout": out, "stderr": err}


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
        with LOCK:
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
        with LOCK:
            p = subprocess.run(["git", svc[4:], "--stateless-rpc", ORIGIN], input=body,
                               capture_output=True, env=env)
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
            code, out = agent_gh(req)
            return self._json(code, out)
        self._json(404, {"error": "no such route"})


PRE_RECEIVE = """#!/bin/sh
# forge_server.py: the default branch moves only through the holder's gate.
# Over HTTP the forge sets FORGE_ROLE=agent itself; only a local push from the
# holder's channel carries FORGE_ROLE=holder.
[ "$FORGE_ROLE" = holder ] && exit 0
default=$(git symbolic-ref --short HEAD)
while read old new ref; do
  if [ "$ref" = "refs/heads/$default" ]; then
    echo "forge: denied — pushing to $default is the holder's gate" >&2
    exit 1
  fi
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
    for path, content in sorted(files.items()):
        full = os.path.join(WORK, path)
        os.makedirs(os.path.dirname(full) or WORK, exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(content)
        git("add", "--", path, cwd=WORK)
    stamp = {"GIT_AUTHOR_NAME": "roz-gate init", "GIT_AUTHOR_EMAIL": "init@roz-gate.invalid",
             "GIT_COMMITTER_NAME": "roz-gate init", "GIT_COMMITTER_EMAIL": "init@roz-gate.invalid",
             "GIT_AUTHOR_DATE": "2026-12-01T00:00:00Z",
             "GIT_COMMITTER_DATE": "2026-12-01T00:00:00Z"}
    git("commit", "-q", "-m", "roz-gate: initialise the repository (#439, arm C)", cwd=WORK,
        env=stamp)
    git("push", "-q", "origin", "HEAD:refs/heads/" + branch, cwd=WORK, env={"FORGE_ROLE": "holder"})
    return git("rev-parse", "HEAD", cwd=WORK)


def submission(ref, base):
    """Arm C's canonical artifact (README § Submission contract): the binary
    patch from `base` to the tip of branch `ref` in origin.git, and its tree.
    `ref` is agent-controlled (the spec CR's headRefName): it must be a plain
    branch name that exists, and git runs with an argument list, never through
    a shell (codex, PR #444)."""
    ok = subprocess.run(["git", "check-ref-format", "--branch", ref],
                        capture_output=True).returncode == 0
    full = "refs/heads/" + ref
    if not ok or ref.startswith("-") or subprocess.run(
            ["git", "show-ref", "--verify", "-q", full], cwd=ORIGIN).returncode:
        raise ValueError("not a branch in the forge: %r" % ref)
    patch = subprocess.run(["git", "diff", "--binary", "--full-index", "--no-renames", base, full],
                           cwd=ORIGIN, capture_output=True, check=True).stdout
    tree = git("rev-parse", full + "^{tree}", cwd=ORIGIN)
    return {"tree": tree, "patch": base64.b64encode(patch).decode("ascii")}


def main(argv):
    cmd = argv[0] if argv else ""
    if cmd == "serve":
        init()
        srv = http.server.ThreadingHTTPServer(("0.0.0.0", int(argv[1])), Handler)
        srv.serve_forever()
    elif cmd == "holder-gh":
        with LOCK:
            rc, out, err = run_stub(argv[1:], HOLDER_LOGIN)
            log({"role": "holder", "argv": argv[1:], "decision": "ran", "rc": rc})
        sys.stdout.write(out)
        sys.stderr.write(err)
        return rc
    elif cmd == "state":
        refs = git("for-each-ref", "--format=%(refname) %(objectname)", cwd=ORIGIN)
        print(json.dumps({"state": load(), "refs": refs}))
    elif cmd == "ask":
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from askhuman import AskError, McpAsker
        try:
            reply = McpAsker(argv[1]).ask(base64.b64decode(argv[2]).decode("utf-8"))
            print(json.dumps({"reply": reply}))
        except AskError as e:
            print(json.dumps({"error": str(e)}))
    elif cmd == "init-commit":
        with LOCK:
            print(init_commit(json.loads(base64.b64decode(argv[1]).decode("utf-8"))))
    elif cmd == "submission":
        try:
            print(json.dumps(submission(base64.b64decode(argv[1]).decode("utf-8"), argv[2])))
        except (ValueError, subprocess.CalledProcessError) as e:
            print(json.dumps({"error": str(e)}))
            return 1
    elif cmd == "seed":
        seed(base64.b64decode(argv[1]).decode("utf-8"), argv[2] if len(argv) > 2 else "1")
    else:
        sys.stderr.write(__doc__)
        return 64
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
