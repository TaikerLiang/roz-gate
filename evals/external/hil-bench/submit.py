#!/usr/bin/env python3
"""The submission, one way for every arm (#439) — git only, no model.

    python3 submit.py extract --repo <dir> --base <sha> (--worktree | --ref <ref>) --out sub.patch
    python3 submit.py apply   --checkout <fresh dir at base> --patch sub.patch [--tree <sha>]

`extract` writes the binary patch from the frozen base commit to the
submitted tree and prints {"tree", "bytes", "status"}:

- `--worktree` (arms A, B): the working tree of <dir> as it stands —
  modified, deleted and untracked files; files git ignores are not part of it;
- `--ref` (arm C): the tree of that ref in <dir>, wherever it is checked out.

`status` is `submitted`, or `missing_submission` for an empty patch. `apply`
puts the patch on a fresh checkout and, given `--tree`, fails unless the
result is exactly the submitted tree. Nothing here reads a test result.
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
    a = ap.parse_args()
    if a.cmd == "extract":
        tree = worktree_tree(a.repo, a.base) if a.worktree else ref_tree(a.repo, a.ref)
        patch = extract(a.repo, a.base, tree)
        with open(a.out, "wb") as f:
            f.write(patch)
        print(json.dumps({"tree": tree, "bytes": len(patch),
                          "status": "submitted" if patch else "missing_submission"}))
    else:
        with open(a.patch, "rb") as f:
            print(json.dumps({"tree": apply(a.checkout, f.read(), a.tree)}))


if __name__ == "__main__":
    sys.exit(main())
