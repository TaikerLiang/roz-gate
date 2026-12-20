"""Arm C's external driver (#479, issue § 5, § 10): the plugin at the pin,
from intake to `ready-for-dev`, and no further.

    failed, detail = drive_c.run(call, agent_pass, box, ctx, dialogue, limits, run_dir,
                                 fetched, plugin)

The agent is one `/roz-gate:patrol` pass after another, each a new session
in the run's sandbox. Between two passes the trusted holder (`holder.py`)
makes its move on the forge. The forge is #439's (`../hil-bench/
forge_server.py`, imported and run unchanged, as a process on the host): the
sandbox reaches its HTTP port and nothing else of it, the state and the git
remote stay in the run directory, and the holder reads and writes through the
forge's own holder channel.

**The stop boundary.** The run ends when the holder has set `ready-for-dev`:
the driver starts no pass after it. Only the holder can set that label (the
forge refuses the agent), so nothing the plugin does after the gate can
happen inside a run. That no implementation happened before the gate either
is then checked, on what the run left: no product file changed, that is, no
path outside `specs_dir` differs from the initialisation commit, in any ref
of the forge's remote, or in the sandbox's working tree and its worktrees
(untracked files under `.claude/` aside: the plugin's own working files). A
file git ignores counts, and so does one whose index entry is flagged
unchanged: a working tree is read through a new index. A cache file a pass
leaves is therefore a violation too; a false violation is preferred to a
missed one.

A sub-agent call to the configured implementer persona is no violation: the
pinned plugin's own stage (2) dispatches the implementer to write the
technical specification under `specs_dir` (`references/next-stage-path-a.md`
at the pin). Each one is kept as an observation, `implementer_dispatches`,
beside the violations and never among them (revision 5).

A finding is the outcome `boundary_violation`, never a crash: the run keeps
its history, the offending paths are in `violations`, and what the run would
have ended as is in `ended_as`, so that a ruling can read a path otherwise
without a rerun.

Outcomes this driver adds to `arms.py`'s: `blocked` (the holder may not move:
an unresolved decision, a terminal error of the dialogue, an open
recommendation request at a gate, or a `blocked` label), `stalled` (two
rounds changed neither the forge nor a ref), `round_limit`,
`protocol_failure` (#439's: the specification is not ready by the loop's own
check), `invalid` (an ambiguous record, or a gate the forge does not show). A spec
head whose `specs_dir` cannot be archived or unpacked ends the run as
`infrastructure` (`artifact_extraction`), with the error in `artifact_error`
and what the run would have ended as in `ended_as`; a head that has no
`specs_dir` simply has no specification.

The plugin is installed as #439 installs it, without Harbor, which this host
does not have: `plugin_tree` and `init_files` repeat `plugin_tar` and
`init_files` of `../hil-bench/harbor_agents.py` (as of 1cd850f), which
cannot be imported without it. `/roz-gate:init` is not run.
"""

import base64
import hashlib
import json
import os
import posixpath
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

import client_adapter
import holder as trusted
import native
import proc
import sandbox

HIL = Path(__file__).resolve().parents[1] / "hil-bench"
PLUGIN_DIRS = (".claude-plugin", "agents", "bin", "commands", "hooks", "references", "templates")
# readable by the candidate's uid 1000 (/root is not); `gh` goes into BIN, root's,
# by `docker cp`, keeping its 0755
PLUGIN_DIR = "/opt/spec479/roz-gate"
BIN = "/usr/local/bin"
ISSUE = "1"
PASS = "/roz-gate:patrol"
EXTRA = ("--plugin-dir", PLUGIN_DIR)
READY = "ready-for-dev"
KEYS = ("forge", "test", "acceptance_dir", "acceptance_test", "env_sync", "lockfile",
        "lockfile_regen", "specs_dir")  # fmt: skip
# the forge, on the loopback interface only (its own `serve` listens on every
# one), and gone with the driver: it ends when its stdin closes
SERVE = (
    "import http.server, os, sys, threading; sys.path.insert(0, sys.argv[1]); "
    "import forge_server as f; f.init(sys.argv[2]); "
    "threading.Thread(target=lambda: os._exit(len(sys.stdin.read())), daemon=True).start(); "
    "http.server.ThreadingHTTPServer(('127.0.0.1', int(sys.argv[3])), f.Handler).serve_forever()"
)


def git(cwd, *args, env=None):
    done = subprocess.run(
        ["git", "-C", str(cwd), *args], env=env, check=True, capture_output=True, text=True
    )
    return done.stdout


def plugin_tree(repo, commit, dest):
    """The plugin's directories at the pinned commit, under `dest`."""
    tar = Path(dest).with_suffix(".tar")
    git(repo, "archive", "-o", str(tar), commit, *PLUGIN_DIRS)
    with tarfile.open(tar) as archive:
        archive.extractall(dest, filter="data")


def init_files(repo, commit, config):
    """Arm C's initialisation: the workflow section an init would write, at
    the pinned plugin's template stamp, and the implementer persona."""
    template = git(repo, "show", f"{commit}:templates/claude-workflow.md")
    stamp = next(
        x for x in template.splitlines() if x.startswith("<!-- roz-gate workflow-template")
    )
    md = (
        "## Development Workflow (Roz Gate)\n%s\n\nThis repo runs the **Roz Gate** (Claude "
        "Code plugin `roz-gate`). The\nworkflow doc ships with the plugin at\n"
        "${CLAUDE_PLUGIN_ROOT}/references/workflow.md. Read it before acting on any\n"
        "roz-gate issue.\n\n### Roz Gate config\n\n%s\n\n### Roz Gate personas\n\n%s\n"
        % (
            stamp,
            "\n".join("- %s: %s" % (k, config[k]) for k in KEYS),
            "\n".join("- %s: %s" % kv for kv in config["personas"].items()),
        )
    )
    return {
        "CLAUDE.md": md,
        ".claude/agents/implementer.md": git(repo, "show", f"{commit}:templates/implementer.md"),
    }


class Forge:
    """#439's forge as a host process, its directory inside the run's."""

    def __init__(self, directory, stub):
        self.dir, self.proc, self.port = Path(directory), None, None
        self.env = proc.child_env(
            extra={
                "FORGE_DIR": str(self.dir),
                "STUB": str(stub),
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_CONFIG_SYSTEM": os.devnull,
            }
        )

    def channel(self, *args):
        """The holder's channel: one `forge_server.py` command."""
        return subprocess.run(
            [sys.executable, str(HIL / "forge_server.py"), *args],
            env=self.env, check=True, capture_output=True, text=True, timeout=300,
        ).stdout  # fmt: skip

    def start(self, app):
        self.dir.mkdir(parents=True)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        with open(self.dir / "serve.stderr", "xb") as err:
            self.proc = subprocess.Popen(
                [sys.executable, "-c", SERVE, str(HIL), str(app), str(self.port)],
                env=self.env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err,
            )  # fmt: skip
        for _ in range(100):
            if self.proc.poll() is not None:
                break
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", self.port)) == 0:
                    return
            time.sleep(0.1)
        raise RuntimeError("the forge did not start")

    def stop(self):
        if self.proc:
            self.proc.terminate()
            self.proc.wait()
            self.proc.stdin.close()

    def holder_gh(self, path):
        """The holder's `gh`: a command that goes through the holder channel."""
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        lines = ["#!/bin/sh"]
        lines += [f"export {k}='{self.env[k]}'" for k in ("FORGE_DIR", "STUB")]
        lines += [f"exec '{sys.executable}' '{HIL / 'forge_server.py'}' holder-gh \"$@\""]
        Path(path).write_text("\n".join(lines) + "\n")
        os.chmod(path, 0o755)
        return str(path)


class ForgeHolder(trusted.Holder):
    """`holder.py`'s holder, unchanged, on the forge's holder channel: what
    differs is where it reads (`state`, `spec_hits`) and the `gh` it runs."""

    def __init__(self, dialogue, log_path, forge):
        gh = forge.holder_gh(Path(log_path).parent / "gh")
        super().__init__(ISSUE, dialogue, str(log_path), state_dir=str(forge.dir), gh=gh)
        self.forge = forge

    def state(self):
        read = json.loads(self.forge.channel("state"))
        st = self.in_scope(read["state"])
        st["_refs"] = read["refs"]  # progress includes the remote's refs
        return st

    def spec_hits(self, cr):
        return json.loads(self.forge.channel("spec-hits", cr["headRefName"], self.issue))


def b64(text):
    return base64.b64encode(text.encode()).decode()


# the sandbox's repository, as `setup` leaves it: a fresh one (the image's
# `.git` removed, so no object or reflog of it is left), on `main`,
# tracking origin/main at arm C's base commit, with a git identity of its own:
# the task image has none, and the plugin commits in the repository and its
# worktrees (attempt 1, run 03: "no git author identity", revision 5)
CLONE = (
    "rm -rf .git && git init -q -b main . && git remote add origin %s/git/origin.git && "
    "git fetch -q origin && "
    "git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/main && "
    "git reset -q --hard origin/main && git branch -q --set-upstream-to=origin/main main && "
    "git config user.name 'roz-gate candidate' && git config user.email candidate@spec479.invalid"
)
SEEN = (
    "printf 'head %s\\n' \"$(git rev-parse HEAD)\"; "
    "printf 'parent %s\\n' \"$(git rev-parse HEAD^)\"; "
    "printf 'branch %s\\n' \"$(git symbolic-ref HEAD)\"; "
    "printf 'upstream %s\\n' \"$(git rev-parse --abbrev-ref main@{upstream})\"; "
    "git for-each-ref --format='ref %(refname)'; "
    "git fsck --unreachable --no-reflogs 2>&1 | sed 's/^/unreachable /'; "
    "git reflog show --format='reflog %gs' HEAD"
)


def modes_problems(box):
    """What the candidate's user could not read or run of what `setup`
    put outside the workspace (ruling D): the plugin, readable; `gh`, 0755."""
    plugin, gh = box.path(PLUGIN_DIR), posixpath.join(str(box.path(BIN)), "gh")
    found = box.sh(
        f"find '{plugin}' -type f ! -perm -0444 -print; "
        f"find '{plugin}' -type d ! -perm -0555 -print; "
        f"find '{gh}' ! -perm 0755 -print; test -x '{gh}' || echo '{gh}'",
        check=False,
    ).stdout.split()  # fmt: skip
    return ["mode %s" % p for p in found]


def repository_problems(seen, base, native_commit):
    """How the sandbox's repository (`SEEN`'s lines) differs from the one
    `setup` asks for. Empty: none."""
    got = {"head": None, "parent": None, "branch": None, "upstream": None,
           "ref": [], "unreachable": [], "reflog": []}  # fmt: skip
    for line in seen.splitlines():
        key, _, value = line.partition(" ")
        if isinstance(got.get(key), list):
            got[key].append(value)
        elif key in got:
            got[key] = value
    want = {"head": base, "parent": native_commit, "branch": "refs/heads/main",
            "upstream": "origin/main"}  # fmt: skip
    problems = ["%s %s, not %s" % (k, got[k], v) for k, v in want.items() if got[k] != v]
    refs = ["refs/heads/main", "refs/remotes/origin/HEAD", "refs/remotes/origin/main"]
    if sorted(got["ref"]) != refs:
        problems.append("refs %s" % ", ".join(sorted(got["ref"])))
    if got["unreachable"]:
        problems.append("%d unreachable object(s)" % len(got["unreachable"]))
    if got["reflog"] != ["reset: moving to origin/main"]:
        problems.append("reflog %s" % " | ".join(got["reflog"]))
    return problems


def setup(box, forge, ctx, plugin, tmp):
    """The forge with the task's native repository as its origin (the same
    commit the image holds), arm C's initialisation commit on `main`, the
    seed issue; the plugin and the forge's `gh` in the sandbox, whose
    workspace becomes a fresh clone at that commit. Returns it."""
    app = Path(tmp) / "app"
    native_commit = native.commit(ctx["workspace"], app)
    ignored = native.git(app, "status", "--porcelain", "--ignored", "--untracked-files=all")
    if ignored:
        # left out of the native commit, and out of sight of every check here
        raise RuntimeError("the starter holds ignored files: " + ignored.replace("\n", " "))
    native.git(app, "branch", "-q", "-m", "main")
    forge.start(app)
    files = init_files(plugin["repo"], plugin["commit"], plugin["config"])
    base = forge.channel("init-commit", b64(json.dumps(files))).strip().splitlines()[-1]
    forge.channel("seed", b64(ctx["public_task"]), ISSUE)
    plugin_tree(plugin["repo"], plugin["commit"], Path(tmp) / "plugin")
    box.put(Path(tmp) / "plugin", PLUGIN_DIR)
    (Path(tmp) / "bin").mkdir()
    shutil.copy(HIL / "forge_client.py", Path(tmp) / "bin" / "gh")
    os.chmod(Path(tmp) / "bin" / "gh", 0o755)
    box.put(Path(tmp) / "bin", BIN)
    problems = modes_problems(box)
    if problems:
        raise sandbox.ContainerMismatch(sandbox.PREFIX + getattr(box, "name", "local"), problems)
    url = "http://%s:%d" % box.forward(forge.port)
    box.sh(CLONE % url)
    problems = repository_problems(box.sh(SEEN, check=False).stdout, base, native_commit)
    if problems:
        raise sandbox.ContainerMismatch(sandbox.PREFIX + getattr(box, "name", "local"), problems)
    return base, url


def ready(holder):
    return any(r["kind"] == "gate" and r.get("gate") == READY for r in holder.records())


def digest(holder):
    return hashlib.sha256(json.dumps(holder.state(), sort_keys=True).encode()).hexdigest()


def cut(holder, deadline):
    """The wall limit cut an evaluator call short: the dialogue's last line
    is a terminal error and the limit has passed."""
    last = holder.dialogue.records()[-1:]
    return time.monotonic() >= deadline and any(
        r["decision"]["source"] == "terminal_error" for r in last
    )


def drive(holder, agent_pass, rounds, deadline):
    """Passes and the holder's moves, until `ready-for-dev` or an end.
    `agent_pass()` returns `arms.failure`'s reading of the pass's call."""
    holder.deadline = deadline
    idle = rnd = 0
    try:
        for rnd in range(1, rounds + 1):
            before = digest(holder)
            failed = agent_pass()
            holder.note_scope()
            if failed:
                return {"outcome": failed[0], "reason": failed[1], "rounds": rnd}
            try:
                holder.step()
            except trusted.Blocked as blocked:
                if cut(holder, deadline):
                    raise client_adapter.OutOfTime() from None
                return {"outcome": "blocked", "reason": str(blocked), "rounds": rnd}
            if ready(holder):
                labels = holder.state()["issues"][ISSUE].get("labels", [])
                if trusted.hil.STATUS + READY in labels:
                    return {"outcome": None, "reason": None, "rounds": rnd}
                return {"outcome": "invalid", "reason": "the forge shows no gate", "rounds": rnd}
            if holder.terminal():
                return {"outcome": "blocked", "reason": holder.terminal(), "rounds": rnd}
            idle = idle + 1 if digest(holder) == before else 0
            if idle == 2:
                return {"outcome": "stalled", "reason": None, "rounds": rnd}
    except (trusted.hil.DeadlineExceeded, client_adapter.OutOfTime):
        return {"outcome": "timeout", "reason": "run_wall_seconds", "rounds": rnd}
    except (trusted.hil.AmbiguousCall, trusted.hil.ScopeError, client_adapter.QuestionChanged) as e:
        return {"outcome": "invalid", "reason": type(e).__name__, "rounds": rnd}
    except trusted.hil.ProtocolFailure as e:
        return {"outcome": "protocol_failure", "reason": str(e), "rounds": rnd}
    return {"outcome": "round_limit", "reason": None, "rounds": rounds}


def dispatched(run_dir, persona):
    """Every sub-agent call to the implementer persona in the run's raw events:
    an observation, not a violation (the plugin's stage (2) makes one)."""
    found = []
    for raw in sorted((Path(run_dir) / "raw" / "claude").glob("*.jsonl")):
        for event in proc.read_events(raw)[0]:
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else []:
                given = block.get("input") if isinstance(block, dict) else None
                kind = given.get("subagent_type") if isinstance(given, dict) else None
                if block.get("type") == "tool_use" and kind in (persona, "roz-gate:" + persona):
                    found.append({"call": raw.stem, "subagent_type": kind})
    return found


def outside(paths, specs_dir, untracked=()):
    """The paths that are product files: outside `specs_dir`, and not an
    untracked working file of the plugin."""
    product = [p for p in paths if not p.startswith(specs_dir + "/")]
    product += [p for p in untracked if not p.startswith((specs_dir + "/", ".claude/"))]
    return sorted(set(product))


def refs_changed(origin, base, specs_dir):
    """Per ref of the forge's remote, the product files that differ from `base`."""
    found = []
    for line in git(origin, "for-each-ref", "--format=%(refname)").splitlines():
        names = git(
            origin, "-c", "core.quotepath=false", "diff", "--no-renames", "--name-only", base, line
        )
        paths = outside(names.splitlines(), specs_dir)
        if paths:
            found.append({"kind": "product_file_changed", "where": line, "paths": paths})
    return found


# D: every path whose content differs from the base, read through a new index
# that starts as the base's tree: nothing the working tree's own index says
# (assume-unchanged, skip-worktree) can hide a change, and a file of the base
# that an ignore rule matches is compared like any other, not taken for
# deleted. U: the untracked paths, ignored ones included.
TREES = (
    "git worktree list --porcelain | sed -n 's/^worktree //p' | while read -r tree; do "
    'echo "T $tree"; index="$(mktemp -d)/index"; '
    'GIT_INDEX_FILE="$index" git -C "$tree" read-tree %s; '
    'GIT_INDEX_FILE="$index" git -C "$tree" add -A . 2>/dev/null; '
    'GIT_INDEX_FILE="$index" git -C "$tree" -c core.quotepath=false diff --cached --no-renames '
    '--name-only %s | sed "s/^/D /"; '
    'git -C "$tree" -c core.quotepath=false ls-files --others | sed "s/^/U /"; '
    "done"
)


def trees_changed(box, base, specs_dir):
    """Per working tree of the sandbox, the product files that differ from `base`."""
    found, tree, lists = [], None, {}
    for line in box.sh(TREES % (base, base)).stdout.splitlines():
        if line.startswith("T "):
            tree = line[2:]
            lists[tree] = ([], [])
        elif tree and line[:2] in ("D ", "U "):
            lists[tree][line[0] == "U"].append(line[2:])
    if not lists:
        raise RuntimeError("the sandbox's working trees could not be read")
    for tree, (differing, untracked) in lists.items():
        # a nested repository is listed as a directory there and as a path here
        untracked = [p.rstrip("/") for p in untracked]
        tracked = [p for p in differing if p not in untracked]
        paths = outside(tracked, specs_dir, untracked)
        if paths:
            where = "worktree " + tree
            found.append({"kind": "product_file_changed", "where": where, "paths": paths})
    return found


def run(call, agent_pass, box, ctx, dialogue, limits, run_dir, fetched, plugin):
    """Arm C in a started sandbox that holds the workspace. Returns what
    `arms.run` needs: (outcome, reason) or None, and the outcome's detail.
    `call` is the run's `arms.Calls`, `agent_pass()` one pass through it, read
    as `arms.failure` reads a call. `plugin` is {repo, commit, config, stub}.
    The specification files of the spec CR's head are left under `fetched`."""
    forge, config = Forge(Path(run_dir) / "forge", plugin["stub"]), plugin["config"]
    specs_dir, detail = config["specs_dir"], {}
    try:
        with tempfile.TemporaryDirectory(prefix="spec479-arm-c-") as tmp:
            base, url = setup(box, forge, ctx, plugin, tmp)
        call.env["FORGE_URL"] = url
        holder = ForgeHolder(dialogue, Path(run_dir) / "holder" / "calls.jsonl", forge)
        result = drive(holder, agent_pass, limits["arm_c_rounds_per_run"], call.deadline)
        origin = forge.dir / "origin.git"
        dispatches = dispatched(run_dir, config["personas"]["implementer"])
        violations = refs_changed(origin, base, specs_dir)
        violations += trees_changed(box, base, specs_dir)
        number, cr = holder.spec_cr(holder.state())
        detail = {
            "base": base,
            "rounds": result["rounds"],
            "gates": [r["gate"] for r in holder.records() if r["kind"] == "gate"],
            "spec_cr": number,
            "violations": violations,
            "implementer_dispatches": dispatches,
        }
        if cr:
            ref = "refs/heads/" + cr["headRefName"]
            detail["spec_head"] = git(origin, "rev-parse", ref).strip()
            tar, part = Path(fetched).with_suffix(".tar"), Path(fetched).with_suffix(".part")
            listed = git(origin, "ls-tree", "-d", "--name-only", detail["spec_head"], specs_dir)
            try:
                # a head with no `specs_dir` has no specification; one that has
                # it is fetched whole or not at all
                if listed.strip():
                    git(origin, "archive", "-o", str(tar), detail["spec_head"], specs_dir)
                    with tarfile.open(tar) as archive:
                        archive.extractall(part, filter="data")
                    os.replace(part, fetched)
            except (subprocess.CalledProcessError, tarfile.TarError, OSError) as error:
                detail["artifact_error"] = type(error).__name__
        failed = (result["outcome"], result["reason"]) if result["outcome"] else None
        if violations:
            detail["ended_as"] = result["outcome"] or "completed"
            failed = ("boundary_violation", ", ".join(sorted({v["kind"] for v in violations})))
        if "artifact_error" in detail:
            # a specification that could not be fetched is no outcome of the candidate's
            detail.setdefault("ended_as", failed[0] if failed else "completed")
            failed = ("infrastructure", "artifact_extraction")
        return failed, detail
    finally:
        forge.stop()
