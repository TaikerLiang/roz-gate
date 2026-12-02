#!/usr/bin/env python3
"""The agent's `gh` in arm C (#439) — stdlib only.

Installed as `gh` in the agent's container. It holds no state and no
credential: each call goes to the trusted forge (`$FORGE_URL/gh`, default
`http://forge:8080`) with the files it names inlined (`--body-file`, `-F`,
`--input`, `-F key=@file`, stdin for `-`) and the current branch, and prints
what the forge answers. A refused call prints the forge's reason and exits 1.
"""

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

URL = os.environ.get("FORGE_URL", "http://forge:8080").rstrip("/")
FILE_FLAGS = ("--body-file", "-F", "--input")


def files_named(argv):
    files, stdin_needed = {}, False
    for i, a in enumerate(argv):
        cands = []
        if a in FILE_FLAGS and i + 1 < len(argv):
            cands.append(argv[i + 1])
        elif a.startswith("--") and a.split("=", 1)[0] in FILE_FLAGS:     # --body-file=<path>
            cands.append(a.split("=", 1)[1])
        if "=@" in a:
            cands.append(a.split("=@", 1)[1])
        for path in cands:
            if path == "-":
                stdin_needed = True
            elif os.path.isfile(path):
                with open(path, encoding="utf-8", errors="replace") as f:
                    files[path] = f.read()
    return files, stdin_needed


def main(argv):
    files, stdin_needed = files_named(argv)
    stdin = sys.stdin.read() if stdin_needed else None   # never block on an open pipe
    branch = subprocess.run(["git", "branch", "--show-current"], capture_output=True,
                            text=True).stdout.strip() or None
    req = urllib.request.Request(URL + "/gh", json.dumps(
        {"argv": argv, "files": files, "stdin": stdin, "branch": branch}).encode("utf-8"),
        {"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            out = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        out = json.loads(e.read() or b"{}")
    except OSError as e:
        sys.stderr.write("gh: the forge is unreachable: %s\n" % e)
        return 1
    sys.stdout.write(out.get("stdout", ""))
    sys.stderr.write(out.get("stderr", ""))
    return int(out.get("rc", 1))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
