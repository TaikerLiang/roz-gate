"""A task's native repository (#479, ruling initial_git_state_2026_12_19).

    sha = native.commit(starter, dest)        # the image's commit, rebuilt on the host
    problems = native.check(box, starter, sha)  # the container's /workspace, before any call
    changed = native.changed(box, starter)    # after the run, .git and the delivery excluded

Every arm starts from the repository the task's image already holds: the
pinned starter, committed once as SWE-Clar's `environments/prepare_task.py`
commits it (`git init`, `git add -A`, "Independent starter" by Benchmark at
2000-01-01), on `master`, clean. The commit id is rebuilt on the host from the
pinned starter with the same recipe, bit for bit, so it is known before any
container starts. Nothing is copied over the image's workspace: it is
compared with the pinned starter (file set, sha256, modes, `.git` excluded)
and its repository with the native commit, and any difference is a
`sandbox.ContainerMismatch`. Arm C's forge builds on the same commit
(`drive_c.setup`).
"""

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

# prepare_task.py at the pin: `git init -q && git add -A && GIT_AUTHOR_DATE=...
# git -c user.name=Benchmark -c user.email=benchmark@example.test commit -qm
# "Independent starter"`, git's default branch `master`
BRANCH, MESSAGE = "master", "Independent starter"
STAMP = {
    "GIT_AUTHOR_NAME": "Benchmark", "GIT_AUTHOR_EMAIL": "benchmark@example.test",
    "GIT_COMMITTER_NAME": "Benchmark", "GIT_COMMITTER_EMAIL": "benchmark@example.test",
    "GIT_AUTHOR_DATE": "2000-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2000-01-01T00:00:00Z",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
}  # fmt: skip

# the same few lines read the starter on the host and the workspace in a
# container: every entry under the working directory but `.git`, its kind,
# its mode and the sha256 of its content (a link: of its target). Only a
# regular file is opened: a FIFO, a socket or a device is its kind alone, so
# reading one never blocks (a FIFO's open waits for a writer)
WALK = r"""
import hashlib, json, os, stat
out = {}
for root, dirs, files in os.walk("."):
    if root == ".":
        dirs[:] = [d for d in dirs if d != ".git"]
    for name in dirs + files:
        path = os.path.join(root, name)[2:]
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode):
            kind, data = "l", os.readlink(path).encode()
        elif stat.S_ISDIR(st.st_mode):
            kind, data = "d", b""
        elif stat.S_ISREG(st.st_mode):
            kind, data = "f", open(path, "rb").read()
        else:
            kind, data = stat.filemode(st.st_mode)[0], b""
        out[path] = [kind, oct(stat.S_IMODE(st.st_mode)), hashlib.sha256(data).hexdigest()]
print(json.dumps(out, sort_keys=True))
"""
GIT = (
    "printf 'head %s\\n' \"$(git rev-parse HEAD)\"; "
    "printf 'branch %s\\n' \"$(git symbolic-ref HEAD)\"; "
    "git for-each-ref --format='ref %(refname)'; "
    "git status --porcelain --untracked-files=all | sed 's/^/status /'"
)


def git(cwd, *args):
    env = {**os.environ, **STAMP}
    return subprocess.run(
        ["git", "-C", str(cwd), *args], env=env, check=True, capture_output=True, text=True
    ).stdout


def commit(starter, dest):
    """The task image's repository, rebuilt at `dest` from the pinned starter.
    Returns its commit id."""
    shutil.copytree(starter, dest, symlinks=True)
    git(dest, "init", "-q", "-b", BRANCH)
    git(dest, "add", "-A")
    git(dest, "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "commit", "-qm",
        MESSAGE)  # fmt: skip
    return git(dest, "rev-parse", "HEAD").strip()


def walk(directory):
    """The entries of a host directory as `WALK` reads them."""
    done = subprocess.run(
        [sys.executable, "-I", "-c", WALK], cwd=directory, check=True, capture_output=True,
        text=True,
    )  # fmt: skip
    return json.loads(done.stdout)


def walk_box(box):
    return json.loads(box.sh("python3 -I -c %s" % shlex.quote(WALK)).stdout)


def differences(before, after, kept=()):
    """Paths added, removed or changed from `before` to `after`, but under `kept`."""

    def free(path):
        return not any(path == k or path.startswith(k + "/") for k in kept)

    found = []
    for path in sorted(set(before) | set(after)):
        if not free(path):
            continue
        if path not in after:
            found.append({"path": path, "change": "removed"})
        elif path not in before:
            found.append({"path": path, "change": "added"})
        elif before[path] != after[path]:
            found.append({"path": path, "change": "changed"})
    return found


def check(box, starter, sha):
    """How the container's workspace differs from the native repository of
    the pinned starter: its files, then its repository. Empty: none."""
    problems = [
        "workspace %s %s" % (d["change"], d["path"])
        for d in differences(walk(starter), walk_box(box))
    ]
    lines = box.sh(GIT, check=False).stdout.splitlines()
    seen = {"head": None, "branch": None, "ref": [], "status": []}
    for line in lines:
        key, _, value = line.partition(" ")
        if isinstance(seen.get(key), list):
            seen[key].append(value)
        elif key in seen:
            seen[key] = value
    if seen["head"] != sha:
        problems.append("HEAD %s, not the native commit %s" % (seen["head"], sha))
    if seen["branch"] != "refs/heads/" + BRANCH:
        problems.append("branch %s, not %s" % (seen["branch"], BRANCH))
    if seen["ref"] != ["refs/heads/" + BRANCH]:
        problems.append("refs %s" % ", ".join(seen["ref"]))
    if seen["status"]:
        problems.append("%d path(s) not clean" % len(seen["status"]))
    return problems


def bytecode(path):
    """Interpreter bytecode (revision 9): a `__pycache__` directory, or a
    `.pyc` file directly in one. Nothing broader: any other file in a
    `__pycache__` directory is not bytecode."""
    parts = path.split("/")
    return parts[-1] == "__pycache__" or (
        len(parts) > 1 and parts[-2] == "__pycache__" and parts[-1].endswith(".pyc")
    )


def changed(box, starter, kept):
    """After a run: what differs in the container's workspace from the pinned
    starter (which `check` showed it was), `.git`, `kept` and interpreter
    bytecode (`bytecode`, revision 9: running the starter's Python writes it)
    excluded."""
    found = differences(walk(Path(starter)), walk_box(box), kept)
    return [d for d in found if not bytecode(d["path"])]
