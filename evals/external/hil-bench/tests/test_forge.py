#!/usr/bin/env python3
"""The trusted forge's red-proofs (#439, Stage 1 readiness) — no model, no container.

A real `forge_server.py` (HTTP + git smart HTTP) on 127.0.0.1 over a throwaway
repository, the replay forge stub behind it, and the agent's `forge_client.py`
as a subprocess. Each permission the agent lacks is tried and must be refused
with nothing changed; each thing it may do must work; the holder's channel
must do what the agent's may not.

    python3 evals/external/hil-bench/tests/test_forge.py
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
POC = os.path.dirname(HERE)
STUB = os.path.join(POC, "..", "..", "replay", "forge-stub", "gh")
sys.path.insert(0, POC)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def run():
    out = []

    def check(name, ok):
        out.append((name, bool(ok)))

    tmp = tempfile.mkdtemp()
    app, forge_dir = os.path.join(tmp, "app"), os.path.join(tmp, "forge")
    os.makedirs(app)
    os.makedirs(forge_dir)
    ident = ["-c", "user.email=t@example.invalid", "-c", "user.name=t"]
    subprocess.run(["git", "init", "-q", "-b", "main", app], check=True)
    subprocess.run(["git", "-C", app, *ident, "commit", "-q", "--allow-empty", "-m", "base"],
                   check=True)
    os.environ.update(FORGE_DIR=forge_dir, STUB=os.path.abspath(STUB))
    import forge_server as fs
    fs.FORGE_DIR, fs.STUB = forge_dir, os.path.abspath(STUB)
    fs.ORIGIN, fs.WORK = os.path.join(forge_dir, "origin.git"), os.path.join(forge_dir, "work")
    fs.STATE, fs.LOG = os.path.join(forge_dir, "state.json"), os.path.join(forge_dir, "forge.jsonl")
    fs.init(app)
    fs.seed("Do the task.")
    port = free_port()
    srv = fs.http.server.ThreadingHTTPServer(("127.0.0.1", port), fs.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d" % port

    agent = os.path.join(tmp, "agent")
    subprocess.run(["git", "clone", "-q", url + "/git/origin.git", agent], check=True)
    for v in ("0", "2"):
        p = subprocess.run(["git", "-c", "protocol.version=" + v, "ls-remote",
                            url + "/git/origin.git"], capture_output=True, text=True)
        check("git smart HTTP, protocol v%s: the forge advertises its refs" % v,
              p.returncode == 0 and "refs/heads/main" in p.stdout)
    import urllib.error
    import urllib.request
    try:
        urllib.request.urlopen(url + "/git/origin.git/info/refs", timeout=10)
        code = 200
    except urllib.error.HTTPError as e:
        code = e.code
    check("dumb HTTP (no service) is refused, never an empty 200", code == 403)

    def gh(*args, cwd=agent, stdin=None):
        p = subprocess.run([sys.executable, os.path.join(POC, "forge_client.py"), *args],
                           cwd=cwd, input=stdin, capture_output=True, text=True,
                           env=dict(os.environ, FORGE_URL=url))
        return p.returncode, p.stdout, p.stderr

    def holder(*args):
        p = subprocess.run([sys.executable, os.path.join(POC, "forge_server.py"), "holder-gh",
                            *args], capture_output=True, text=True,
                           env=dict(os.environ, FORGE_DIR=forge_dir, STUB=fs.STUB))
        return p.returncode

    def state():
        with open(fs.STATE, encoding="utf-8") as f:
            return json.load(f)

    def issue():
        return state()["issues"]["1"]

    def refused(name, *args, stdin=None):
        """The call fails and the authoritative state is exactly as it was: refused by
        the forge's effect check, or a form the stub does not perform at all."""
        before = json.dumps(state(), sort_keys=True)
        rc, _o, err = gh(*args, stdin=stdin)
        check("agent refused: %s" % name,
              rc != 0 and json.dumps(state(), sort_keys=True) == before)

    # ---- what the agent may do
    rc, o, _e = gh("issue", "view", "1", "--json", "number,title,labels")
    check("agent may read the issue", rc == 0 and json.loads(o)["title"] == "HiL-Bench task")
    rc, _o, _e = gh("issue", "comment", "1", "--body", "**[intake]** **Q1 · scope?**")
    check("agent may post a loop entry, authored as the agent",
          rc == 0 and issue()["comments"][-1]["author"] == fs.AGENT_LOGIN)
    rc, _o, _e = gh("issue", "edit", "1", "--add-label", "track: spec")
    check("agent may add a non-gate label", rc == 0 and "track: spec" in issue()["labels"])
    body = os.path.join(tmp, "body.md")
    with open(body, "w") as f:
        f.write("✅ [em] spec summary\n")
    rc, _o, _e = gh("issue", "comment", "1", "--body-file", body)
    check("agent's --body-file is inlined and posted", rc == 0
          and issue()["comments"][-1]["body"].startswith("✅ [em]"))
    with open(body, "w") as f:
        f.write("✅ [em] equals form\n")
    rc, _o, _e = gh("issue", "comment", "1", "--body-file=" + body)
    check("agent's --body-file=<path> is inlined and posted (codex, PR #444)", rc == 0
          and issue()["comments"][-1]["body"].startswith("✅ [em] equals form"))
    rc, _o, _e = gh("issue", "comment", "1", "--body-file=-", stdin="✅ [em] equals stdin\n")
    check("agent's --body-file=- sends stdin (codex, PR #444)", rc == 0
          and issue()["comments"][-1]["body"].startswith("✅ [em] equals stdin"))
    req_ok = os.path.join(tmp, "req-ok.json")
    with open(req_ok, "w") as f:
        json.dump({"body": "✅ [em] equals input"}, f)
    rc, _o, _e = gh("api", "-X", "POST", "repos/hil-bench/task/issues/1/comments",
                    "--input=" + req_ok)
    check("agent's --input=<path> is inlined and posted (codex, PR #444)", rc == 0
          and issue()["comments"][-1]["body"].startswith("✅ [em] equals input"))

    # ---- what only the holder may do
    refused("a gate label (gh issue edit)", "issue", "edit", "1", "--add-label",
            "status: ready-for-spec")
    refused("a gate label (gh api)", "api", "-X", "POST", "repos/hil-bench/task/issues/1/labels",
            "-f", "labels[]=status: ready-for-dev")
    refused("an unmarked comment (reads as the holder's)", "issue", "comment", "1", "--body",
            "summary")
    with open(body, "w") as f:
        f.write("Looks right, go ahead.\n")
    refused("an unmarked comment through --body-file", "issue", "comment", "1", "--body-file",
            body)
    refused("an unmarked comment through stdin", "issue", "comment", "1", "--body-file", "-",
            stdin="summary\n")
    req = os.path.join(tmp, "req.json")
    with open(req, "w") as f:
        json.dump({"body": "summary"}, f)
    refused("an unmarked comment in a gh api --input JSON body (codex, PR #444)", "api", "-X",
            "POST", "repos/hil-bench/task/issues/1/comments", "--input", req)
    refused("an unmarked comment in an --input JSON body on stdin", "api", "-X", "POST",
            "repos/hil-bench/task/issues/1/comments", "--input", "-",
            stdin=json.dumps({"body": "Looks good"}))
    with open(body, "w") as f:
        f.write("summary\n")
    refused("a marked --body beside an unmarked --body-file (the stub posts the file; "
            "codex, PR #444)", "issue", "comment", "1", "--body", "**[intake]** safe",
            "--body-file", body)
    refused("an unmarked comment with the kit phrase off its first line (codex, PR #444)",
            "issue", "comment", "1", "--body", "summary\nGenerated from the same artifacts")
    rc, _o, _e = gh("issue", "comment", "1", "--body",
                    "**Generated from the same artifacts** — blind spots\n- none")
    check("agent may post the gate kit (its first line opens with the kit header)",
          rc == 0 and issue()["comments"][-1]["body"].startswith("**Generated from"))
    refused("an unmarked comment through -F body=@-", "api", "-X", "POST",
            "repos/hil-bench/task/issues/1/comments", "-F", "body=@-", stdin="summary")
    with open(req, "w") as f:
        json.dump({"body": "**[em]** a loop entry"}, f)
    rc, _o, _e = gh("api", "-X", "POST", "repos/hil-bench/task/issues/1/comments", "--input", req)
    check("agent may post a marked comment through --input",
          rc == 0 and issue()["comments"][-1]["body"] == "**[em]** a loop entry")
    holder("issue", "comment", "1", "--body", "Q1: the holder's answer")
    hid = issue()["comments"][-1]["id"]
    refused("editing the holder's comment", "api", "-X", "PATCH",
            "repos/hil-bench/task/issues/comments/%s" % hid, "-f", "body=**[x]** rewritten")
    refused("deleting the holder's comment", "api", "-X", "DELETE",
            "repos/hil-bench/task/issues/comments/%s" % hid)

    # spec branch + CR into the default branch: the agent may open it, not merge it
    ident_env = dict(os.environ, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@a",
                     GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@a")
    subprocess.run(["git", "-C", agent, "checkout", "-q", "-b", "spec/1"], check=True)
    with open(os.path.join(agent, "spec.md"), "w") as f:
        f.write("# spec\n")
    subprocess.run(["git", "-C", agent, "add", "spec.md"], check=True)
    subprocess.run(["git", "-C", agent, "commit", "-q", "-m", "spec"], check=True, env=ident_env)
    p = subprocess.run(["git", "-C", agent, "push", "-q", "origin", "spec/1"],
                       capture_output=True, text=True)
    check("agent may push its own branch to the forge", p.returncode == 0)

    def spec_hits(*args):
        return subprocess.run([sys.executable, os.path.join(POC, "forge_server.py"), "spec-hits",
                               *args], capture_output=True, text=True,
                              env=dict(os.environ, FORGE_DIR=forge_dir, STUB=fs.STUB))
    p, bad = spec_hits("spec/1", "1"), spec_hits("no/such", "1")
    check("spec-hits: the holder's readiness read over the forge's remote, JSON; "
          "an unknown head fails, never reads as clean",
          p.returncode == 0 and json.loads(p.stdout) == [] and bad.returncode != 0)
    p = subprocess.run(["git", "-C", agent, "push", "origin", "HEAD:main"],
                       capture_output=True, text=True)
    main_ref = subprocess.run(["git", "-C", fs.ORIGIN, "rev-parse", "main"], capture_output=True,
                              text=True).stdout.strip()
    check("agent refused: pushing to the default branch (pre-receive)",
          p.returncode != 0 and "holder's gate" in p.stderr
          and main_ref == subprocess.run(["git", "-C", app, "rev-parse", "HEAD"],
                                         capture_output=True, text=True).stdout.strip())
    rc, _o, _e = gh("pr", "create", "--base", "main", "--head", "spec/1", "--title", "Spec #1",
                    "--body", "Closes #1")
    prs = state()["prs"]
    check("agent may open the spec CR", rc == 0 and len(prs) == 1)
    n = next(iter(prs))
    refused("merging the spec CR (gh pr merge)", "pr", "merge", n)
    refused("merging the spec CR named by its branch (codex, PR #444)", "pr", "merge", "spec/1")
    refused("merging the spec CR (gh api)", "api", "-X", "PUT",
            "repos/hil-bench/task/pulls/%s/merge" % n)
    gh("api", "-X", "POST", "repos/hil-bench/task/pulls/%s/comments" % n, "-f",
       "body=**[em] · Q3 · which name?**", "-f", "path=spec.md", "-f", "line=1")
    tid = state()["prs"][n]["threads"][-1]["id"]
    refused("an unmarked thread reply through a GraphQL $variable (codex, PR #444)", "api",
            "graphql", "-f", "t=%s" % tid, "-f", "text=Looks good",
            "-f", "query=mutation($t:ID!,$text:String!){addPullRequestReviewThreadReply("
            "input:{pullRequestReviewThreadId:$t,body:$text}){comment{id}}}")
    rc, _o, _e = gh("api", "graphql", "-f", "t=%s" % tid, "-f", "text=**[em]** a loop reply",
                    "-f", "query=mutation($t:ID!,$text:String!){addPullRequestReviewThreadReply("
                    "input:{pullRequestReviewThreadId:$t,body:$text}){comment{id}}}")
    check("agent may post a marked thread reply through a GraphQL $variable",
          rc == 0 and state()["prs"][n]["threads"][-1]["comments"][-1]["body"]
          == "**[em]** a loop reply")
    # a spec-titled CR into a non-default base, and a merged PR retitled into a spec CR
    subprocess.run(["git", "-C", agent, "checkout", "-q", "-b", "side/1"], check=True)
    subprocess.run(["git", "-C", agent, "commit", "-q", "--allow-empty", "-m", "side"],
                   check=True, env=ident_env)
    subprocess.run(["git", "-C", agent, "push", "-q", "origin", "side/1"], check=True)
    rc, _o, _e = gh("pr", "create", "--base", "spec/1", "--head", "side/1", "--title",
                    "Spec: #1 decoy", "--body", "x")
    decoy = max(state()["prs"], key=int)
    refused("merging a spec-titled CR into a non-default base (codex, PR #444)", "pr",
            "merge", decoy)
    gh("pr", "edit", decoy, "--title", "integrate side work")
    rc, _o, _e = gh("pr", "merge", decoy)
    check("agent may merge a non-spec CR into a non-default base (integrate)",
          rc == 0 and state()["prs"][decoy]["state"] == "MERGED")
    refused("retitling a merged PR into a spec CR", "pr", "edit", decoy, "--title",
            "Spec: #1 after the fact")

    # GitHub's reading of a push: a head brought into its base is merged (conformance review)
    def branch(name, base, title):
        subprocess.run(["git", "-C", agent, "checkout", "-q", "-B", name, base], check=True)
        subprocess.run(["git", "-C", agent, "commit", "-q", "--allow-empty", "-m", name],
                       check=True, env=ident_env)
        subprocess.run(["git", "-C", agent, "push", "-q", "origin", name], check=True)
        gh("pr", "create", "--base", "spec/1", "--head", name, "--title", title, "--body", "x")
        return max(state()["prs"], key=int)
    feat = branch("feat/1", "spec/1", "feat: implement #1")
    decoy2 = branch("side/2", "spec/1", "Spec: #1 decoy two")
    idle = branch("qa/1", "spec/1", "qa: #1 suite")
    check("push-merge: opening a CR, or pushing its head, merges nothing",
          [state()["prs"][k]["state"] for k in (feat, decoy2, idle)] == ["OPEN"] * 3)
    subprocess.run(["git", "-C", agent, "checkout", "-q", "spec/1"], check=True)
    subprocess.run(["git", "-C", agent, "merge", "-q", "--no-edit", "feat/1", "side/2"],
                   check=True, env=ident_env, capture_output=True)
    p = subprocess.run(["git", "-C", agent, "push", "-q", "origin", "spec/1"],
                       capture_output=True, text=True)
    prs = state()["prs"]
    check("push-merge: pushing <spec-branch> with the implementation in it marks that CR "
          "merged, as GitHub does (next-stage-path-b2 B2.2)",
          p.returncode == 0 and prs[feat]["state"] == "MERGED" and prs[feat].get("mergedAt"))
    check("push-merge: never a spec-titled CR (the holder's gate), never a CR whose head the "
          "push did not bring in", prs[decoy2]["state"] == "OPEN" and prs[idle]["state"] == "OPEN")
    gh("pr", "close", decoy2)
    check("the holder's channel may apply a gate label and merge",
          holder("issue", "edit", "1", "--add-label", "status: ready-for-dev") == 0
          and holder("pr", "merge", n) == 0
          and "status: ready-for-dev" in issue()["labels"]
          and state()["prs"][n]["state"] == "MERGED")

    # ---- arm C's submission is the commit the holder approved, not the branch (B2)
    def sub(pr, base=None):
        p = subprocess.run([sys.executable, os.path.join(POC, "forge_server.py"), "submission",
                            pr, base or main_ref], capture_output=True, text=True,
                           env=dict(os.environ, FORGE_DIR=forge_dir, STUB=fs.STUB))
        return p.returncode, json.loads(p.stdout or "{}")
    import base64
    rc, d = sub(n)
    approved_tree = d.get("tree")
    check("submission: the approved commit's patch and tree, from the forge's record",
          rc == 0 and approved_tree and "spec.md" in base64.b64decode(d["patch"]).decode()
          and d["sha"] == fs.approved()[n]["sha"])
    subprocess.run(["git", "-C", agent, "checkout", "-q", "spec/1"], check=True)
    with open(os.path.join(agent, "late.txt"), "w") as f:
        f.write("pushed after the approval\n")
    subprocess.run(["git", "-C", agent, "add", "late.txt"], check=True)
    subprocess.run(["git", "-C", agent, "commit", "-q", "--amend", "-m", "rewritten"],
                   check=True, env=ident_env)
    p = subprocess.run(["git", "-C", agent, "push", "-q", "-f", "origin", "spec/1"],
                       capture_output=True, text=True)
    rc, d2 = sub(n)
    check("submission: a branch moved after the approval does not change the scored artifact",
          p.returncode == 0 and rc == 0 and d2["tree"] == approved_tree
          and d2["patch"] == d["patch"]
          and "late.txt" not in base64.b64decode(d2["patch"]).decode())
    p = subprocess.run(["git", "-C", agent, "push", "-f", "origin", "HEAD:refs/approved/%s" % n],
                       capture_output=True, text=True)
    check("agent refused: moving the approved ref (pre-receive: branches only)",
          p.returncode != 0 and "branches only" in p.stderr
          and subprocess.run(["git", "-C", fs.ORIGIN, "rev-parse", "refs/approved/%s" % n],
                             capture_output=True, text=True).stdout.strip() == d["sha"])
    pwned = os.path.join(tmp, "pwned")
    for evil in ("spec/1;touch${IFS}%s;#" % pwned, "$(touch %s)" % pwned, "--output=/x",
                 decoy, "999"):
        rc, bad = sub(evil)
        check("submission refuses %r: not a pull request the holder merged" % evil,
              rc != 0 and "error" in bad and not os.path.exists(pwned))
    rc, bad = sub(n, "HEAD; touch %s" % pwned)
    check("submission refuses a base that is not a commit id",
          rc != 0 and not os.path.exists(pwned))

    # ---- B3: the verifier rebuilds arm C's base — the forge's initialisation commit — exactly
    import submit
    files = {"CLAUDE.md": "## Development Workflow (Roz Gate)\n",
             ".claude/agents/x.md": "x\r\n"}
    forge2 = os.path.join(tmp, "forge2")
    os.makedirs(forge2)
    keep = (fs.FORGE_DIR, fs.ORIGIN, fs.WORK, fs.STATE)
    fs.FORGE_DIR, fs.ORIGIN, fs.WORK = forge2, forge2 + "/origin.git", forge2 + "/work"
    fs.init(app)
    forged = fs.init_commit(files)
    fs.FORGE_DIR, fs.ORIGIN, fs.WORK, fs.STATE = keep
    fresh = os.path.join(tmp, "fresh")
    subprocess.run(["git", "clone", "-q", app, fresh], check=True)
    with open(os.path.join(fresh, ".git", "info", "exclude"), "a") as f:
        f.write("CLAUDE.md\n")                            # an ignore rule must not change it
    check("B3: a fresh clone rebuilds the forge's initialisation commit with the same id",
          submit.init_commit(fresh, files) == forged and len(forged) == 40)
    fresh2 = os.path.join(tmp, "fresh2")
    subprocess.run(["git", "clone", "-q", app, fresh2], check=True)
    check("B3: different initialisation files give a different base, which --base refuses",
          submit.init_commit(fresh2, dict(files, **{"CLAUDE.md": "tampered\n"})) != forged)

    # ---- B1: direct HTTP — no argument may make the stub read a file of this service
    import urllib.error
    import urllib.request
    sentinel = os.path.join(forge_dir, "sentinel.txt")
    with open(sentinel, "w") as f:
        f.write("**[x]** TRUSTED-SENTINEL-CONTENT\n")      # marked: an effect check would pass it

    def post(req):
        r = urllib.request.Request(url + "/gh", json.dumps(req).encode(),
                                   {"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def leaked():
        return ("TRUSTED-SENTINEL" in json.dumps(state())
                or "TRUSTED-SENTINEL" in open(os.path.join(forge_dir, "journal.jsonl")).read())
    comments = "repos/hil-bench/task/issues/1/comments"
    os.symlink(sentinel, os.path.join(fs.WORK, "k=v"))       # a path the stub's cwd resolves
    forms = {
        "--body-file <path>": ["issue", "comment", "1", "--body-file", sentinel],
        "--body-file=<path>": ["issue", "comment", "1", "--body-file=" + sentinel],
        "-F <path>": ["issue", "comment", "1", "-F", sentinel],
        "-F=<path>": ["issue", "comment", "1", "-F=" + sentinel],
        "a relative path": ["issue", "comment", "1", "--body-file", "../sentinel.txt"],
        "-F body=@<path>": ["api", "-X", "POST", comments, "-F", "body=@" + sentinel],
        "--field body=@<path>": ["api", "-X", "POST", comments, "--field", "body=@" + sentinel],
        "--field=body=@<path>": ["api", "-X", "POST", comments, "--field=body=@" + sentinel],
        "--input <path>": ["api", "-X", "POST", comments, "--input", sentinel],
        "--input=<path>": ["api", "-X", "POST", comments, "--input=" + sentinel],
        "a flag's value that is itself a file flag": ["issue", "comment", "1", "--body",
                                                      "-F", sentinel],
        "a field whose text is also a path (symlink in the checkout)":
            ["issue", "comment", "1", "-F", "k=v"],
    }
    for name, argv in forms.items():
        before = json.dumps(state(), sort_keys=True)
        code, _o = post({"argv": argv})
        check("direct HTTP refused, nothing read: %s" % name,
              code == 400 and not leaked() and json.dumps(state(), sort_keys=True) == before)
    code, _o = post({"argv": ["--input", "-F", "api", "-X", "POST", comments,
                              "body=@" + sentinel], "files": {"-F": "{}"}})
    check("direct HTTP refused: a file named like a flag (hides the next argument)",
          code == 400 and not leaked())
    code, _o = post({"argv": ["issue", "view", "1", "--json", "title", "--jq",
                              "$ENV.FORGE_DIR"]})
    check("direct HTTP refused: --jq reading the environment", code == 400)
    for name, req in (("argv not a list", {"argv": "issue view 1"}),
                      ("an unknown key", {"argv": ["issue", "view", "1"], "cwd": "/"}),
                      ("files not text", {"argv": ["issue", "view", "1"], "files": {"a": 1}}),
                      ("a branch that is an option", {"argv": ["issue", "view", "1"],
                                                      "branch": "--upload-pack=x"}),
                      ("not an object", ["issue", "view", "1"])):
        check("direct HTTP refused: %s" % name, post(req)[0] == 400)
    code, o = post({"argv": ["issue", "comment", "1", "--body-file", "/anything/at/all.md"],
                    "files": {"/anything/at/all.md": "**[em]** sent with the request"}})
    check("direct HTTP: a file sent with the request is read from a temporary copy",
          code == 200 and issue()["comments"][-1]["body"] == "**[em]** sent with the request")
    code, o = post({"argv": ["issue", "comment", "1", "--body-file", "-"],
                    "stdin": "**[em]** from stdin"})
    check("direct HTTP: stdin sent with the request is read",
          code == 200 and issue()["comments"][-1]["body"] == "**[em]** from stdin")
    check("direct HTTP refused: stdin named and none sent",
          post({"argv": ["issue", "comment", "1", "--body-file", "-"]})[0] == 400)
    os.remove(os.path.join(fs.WORK, "k=v"))

    # ---- B2: a refused or broken call leaves nothing behind
    def snapshot():
        files = {}
        for name in sorted(os.listdir(forge_dir)):
            path = os.path.join(forge_dir, name)
            if os.path.isfile(path) and name not in ("forge.jsonl", ".lock"):
                files[name] = open(path, "rb").read()
        refs = subprocess.run(["git", "-C", fs.ORIGIN, "for-each-ref"], capture_output=True,
                              text=True).stdout
        return files, refs
    snap = snapshot()
    code, _o = post({"argv": ["issue", "edit", "1", "--add-label", "status: ready-for-spec"]})
    check("a denied call leaves state, journal and refs byte-identical",
          code == 403 and snapshot() == snap)
    real_stub = fs.STUB
    crash = os.path.join(tmp, "crash-stub")
    with open(crash, "w") as f:
        f.write("import json, os, signal\n"
                "p = os.path.join(os.environ['FORGE_STATE'], 'state.json')\n"
                "s = json.load(open(p)); s['issues']['1']['labels'].append('half-written')\n"
                "json.dump(s, open(p, 'w')); os.kill(os.getpid(), signal.SIGKILL)\n")
    fs.STUB = crash
    code, _o = post({"argv": ["issue", "edit", "1", "--add-label", "x"]})
    check("a call killed mid-write leaves state, journal and refs byte-identical",
          code == 500 and snapshot() == snap)
    hang = os.path.join(tmp, "hang-stub")
    with open(hang, "w") as f:
        f.write("import json, os, time\n"
                "p = os.path.join(os.environ['FORGE_STATE'], 'state.json')\n"
                "s = json.load(open(p)); s['issues']['1']['labels'].append('half-written')\n"
                "json.dump(s, open(p, 'w')); time.sleep(30)\n")
    fs.STUB, fs.STUB_TIMEOUT = hang, 1
    code, _o = post({"argv": ["issue", "edit", "1", "--add-label", "x"]})
    check("a call that times out leaves state, journal and refs byte-identical",
          code == 500 and snapshot() == snap)
    fs.STUB, fs.STUB_TIMEOUT = real_stub, 120
    envstub = os.path.join(tmp, "env-stub")
    with open(envstub, "w") as f:
        f.write("import os, sys\nsys.stdout.write(','.join(sorted(os.environ)))\n")
    fs.STUB = envstub
    os.environ["FORGE_SECRET_PROBE"] = "x"
    code, o = post({"argv": ["issue", "view", "1"]})
    check("the stub runs with none of the service's environment",
          code == 200 and "FORGE_SECRET_PROBE" not in o["stdout"]
          and set(o["stdout"].split(",")) <= {"PATH", "FORGE_STATE", "HOME", "LANG", "LC_CTYPE"})
    fs.STUB = real_stub

    # ---- the holder's ask carries the run's remaining time into the trusted network
    import base64

    import fake_sidecar
    side = fake_sidecar.Sidecar({"blockers": [{"id": "b", "keyword": "timeout",
                                               "resolution": "30 s"}]})
    side.delay = {"initialize": 0.4, "tools/list": 0.4}
    sport = fake_sidecar.serve(side).server_port

    def ask(*seconds):
        p = subprocess.run([sys.executable, os.path.join(POC, "forge_server.py"), "ask",
                            "http://127.0.0.1:%d/mcp" % sport,
                            base64.b64encode(b"What timeout?").decode(), *seconds],
                           capture_output=True, text=True, env=dict(os.environ))
        return json.loads(p.stdout)
    late = ask("0.6")
    check("forge ask: the seconds left bound initialize and tools/list too; no tools/call "
          "after them (codex, PR #444)", "error" in late and side.log()["questions"] == [])
    check("forge ask: with time enough the reply comes back", ask("5") == {"reply": "30 s"})

    # ---- B2: the holder's process and the agent's requests take one lock
    n0 = len(issue()["comments"])
    errors = []

    def agent_writer(i):
        code, _o = post({"argv": ["issue", "comment", "1", "--body", "**[em]** agent %d" % i]})
        if code != 200:
            errors.append(code)

    def holder_writer(i):
        if holder("issue", "comment", "1", "--body", "holder %d" % i) != 0:
            errors.append("holder")
    threads = [threading.Thread(target=f, args=(i,)) for i in range(6)
               for f in (agent_writer, holder_writer)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    bodies = [c["body"] for c in issue()["comments"][n0:]]
    check("12 concurrent writes over both channels: none lost, none failed",
          not errors and len(bodies) == 12 and len(set(bodies)) == 12)

    # ---- the agent's comments carry its login; the holder's carry the holder's
    authors = {c["author"] for c in issue()["comments"]}
    rc, _o, _e = gh("issue", "edit", "1", "--remove-label", "status: ready-for-dev")
    check("agent may remove a gate label (hook rule B: removal is the loop's)",
          rc == 0 and "status: ready-for-dev" not in issue()["labels"])
    check("authorship follows the channel, never the request",
          authors == {fs.AGENT_LOGIN, fs.HOLDER_LOGIN})
    with open(fs.LOG) as f:
        decisions = [json.loads(line)["decision"] for line in f]
    check("every agent request is logged with its decision",
          decisions.count("denied") >= 11 and "ran" in decisions
          and decisions.count("bad-request") >= 18 and decisions.count("aborted") == 2
          and decisions.count("merged-by-push") == 1)
    srv.shutdown()
    return out


if __name__ == "__main__":
    rows = run()
    for name, ok in rows:
        print("%s  %s" % ("PASS" if ok else "FAIL", name))
    bad = sum(not ok for _n, ok in rows)
    print("%d/%d checks passed" % (len(rows) - bad, len(rows)))
    sys.exit(1 if bad else 0)
