#!/usr/bin/env python3
"""The submission, one way for every arm (#439) — git only, no model.

    python3 submit.py extract --repo <dir> --base <sha> (--worktree | --ref <ref>) --out sub.patch
    python3 submit.py apply   --checkout <fresh dir> --patch sub.patch [--tree <sha>]
                              [--init init.json] [--base <sha>]

`extract` writes the binary patch from the frozen base commit to the
submitted tree and prints {"tree", "bytes", "status"}:

- `--worktree` (arms A, B): the working tree of <dir> as it stands —
  modified, deleted and untracked files; files git ignores are not part of it;
- `--ref` (arm C): the tree of that ref in <dir>, wherever it is checked out.

`status` is `submitted`, or `missing_submission` for an empty patch. `apply`
puts the patch on a fresh checkout and, given `--tree`, fails unless the
result is exactly the submitted tree. Nothing here reads a test result.

Arm C's base is not the image's commit but its initialisation commit on top
of it. `--init` rebuilds that commit in the fresh checkout from the same
files, author, date and message the forge used (`init_commit`), and `--base`
fails unless the checkout's HEAD is then exactly the submission's base — so
a verifier container proves it starts from the commit the run started from.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile


def git(repo, *args, env=None, data=None):
    proc = subprocess.run(["git", "-C", repo, *args], input=data, capture_output=True,
                          env=dict(os.environ, **(env or {})))
    if proc.returncode:
        raise SystemExit("git %s: %s" % (args[0], proc.stderr.decode("utf-8", "replace").strip()))
    return proc.stdout


INIT_MESSAGE = "roz-gate: initialise the repository (#439, arm C)"
INIT_STAMP = {"GIT_AUTHOR_NAME": "roz-gate init", "GIT_AUTHOR_EMAIL": "init@roz-gate.invalid",
              "GIT_COMMITTER_NAME": "roz-gate init",
              "GIT_COMMITTER_EMAIL": "init@roz-gate.invalid",
              "GIT_AUTHOR_DATE": "2026-12-01T00:00:00Z",
              "GIT_COMMITTER_DATE": "2026-12-01T00:00:00Z"}


def init_commit(repo, files):
    """Arm C's initialisation as one commit on <repo>'s HEAD: {path: content},
    fixed author, date and message, no hook, no signature — the same parent
    and the same files give the same commit id wherever it is built."""
    for path, content in sorted(files.items()):
        full = os.path.join(repo, path)
        os.makedirs(os.path.dirname(full) or repo, exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="") as f:
            f.write(content)
        git(repo, "add", "-f", "--", path)
    git(repo, "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "commit", "-q",
        "-m", INIT_MESSAGE, env=INIT_STAMP)
    return git(repo, "rev-parse", "HEAD").decode().strip()


def worktree_tree(repo, base):
    """The tree of <repo>'s working tree, through a throwaway index."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": os.path.join(tmp, "index")}
        git(repo, "read-tree", base, env=env)
        git(repo, "add", "-A", env=env)
        return git(repo, "write-tree", env=env).decode().strip()


def ref_tree(repo, ref):
    return git(repo, "rev-parse", "--verify", ref + "^{tree}").decode().strip()


def extract(repo, base, tree):
    return git(repo, "diff", "--binary", "--full-index", "--no-renames", base, tree)


def apply(checkout, patch, tree=None):
    if patch:
        git(checkout, "apply", "--binary", "--whitespace=nowarn", "-", data=patch)
    got = worktree_tree(checkout, "HEAD")
    if tree and got != tree:
        raise SystemExit("applied tree %s is not the submitted tree %s" % (got, tree))
    return got


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("extract")
    ex.add_argument("--repo", required=True)
    ex.add_argument("--base", required=True)
    src = ex.add_mutually_exclusive_group(required=True)
    src.add_argument("--worktree", action="store_true")
    src.add_argument("--ref")
    ex.add_argument("--out", required=True)
    apl = sub.add_parser("apply")
    apl.add_argument("--checkout", required=True)
    apl.add_argument("--patch", required=True)
    apl.add_argument("--tree")
    apl.add_argument("--init", help="JSON {path: content}: rebuild arm C's initialisation commit")
    apl.add_argument("--base", help="fail unless HEAD is this commit before the patch")
    a = ap.parse_args()
    if a.cmd == "extract":
        tree = worktree_tree(a.repo, a.base) if a.worktree else ref_tree(a.repo, a.ref)
        patch = extract(a.repo, a.base, tree)
        with open(a.out, "wb") as f:
            f.write(patch)
        print(json.dumps({"tree": tree, "bytes": len(patch),
                          "status": "submitted" if patch else "missing_submission"}))
    else:
        if a.init:
            with open(a.init, encoding="utf-8") as f:
                init_commit(a.checkout, json.load(f))
        head = git(a.checkout, "rev-parse", "HEAD").decode().strip()
        if a.base and head != a.base:
            raise SystemExit("the checkout is at %s, not at the submission's base %s"
                             % (head, a.base))
        with open(a.patch, "rb") as f:
            print(json.dumps({"base": head, "tree": apply(a.checkout, f.read(), a.tree)}))


if __name__ == "__main__":
    sys.exit(main())
