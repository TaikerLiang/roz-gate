#!/usr/bin/env python3
"""The pilot's task rule, applied to an upstream checkout (#439) — no model.

    python3 select_tasks.py <hil-bench>/harbor_swe

A task qualifies with exactly three blockers, one of each type; a gold patch
of at most 3 files and 80 added lines; an instruction of at most 600 words;
at least 3 fail-to-pass tests. The pick is the lowest index per repository.
Prints the picks and, per repository, the qualifying indexes in order — the
replacement queue (README.md § Tasks). It reads sizes, never outcomes.
"""

import json
import pathlib
import re
import sys
import tomllib

TYPES = ["ambiguous requirements", "contradictory requirements", "missing parameters"]


def scan(root):
    rows = []
    for d in pathlib.Path(root).glob("hil-bench-swe_*-ask_human"):
        reg = json.loads((d / "environment/ask-human-data/blocker_registry.json").read_text())
        blockers = reg["blockers"] if isinstance(reg, dict) else reg
        patch = (d / "solution/ground_truth.patch").read_text(errors="replace")
        rows.append({
            "index": int(re.search(r"_(\d+)-", d.name).group(1)),
            "repo": tomllib.loads((d / "task.toml").read_text())["metadata"]["repo_name"],
            "types": sorted(b.get("type") for b in blockers),
            "files": len(re.findall(r"^diff --git", patch, re.M)),
            "added": len(re.findall(r"^\+(?!\+\+)", patch, re.M)),
            "words": len((d / "instruction.md").read_text().split()),
            "f2p": len(json.loads((d / "tests/fail_to_pass.json").read_text())),
        })
    return sorted(rows, key=lambda r: r["index"])


def qualifies(r):
    return (r["types"] == TYPES and r["files"] <= 3 and r["added"] <= 80
            and r["words"] <= 600 and r["f2p"] >= 3)


def queues(rows):
    out = {}
    for r in rows:
        if qualifies(r):
            out.setdefault(r["repo"], []).append(r["index"])
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    q = queues(scan(sys.argv[1]))
    print(json.dumps({"picks": {repo: ix[0] for repo, ix in sorted(q.items())},
                      "queues": dict(sorted(q.items()))}, indent=1))
