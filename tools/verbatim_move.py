#!/usr/bin/env python3
"""verbatim_move — show that a move moved text and reworded none of it (#488).

    python3 tools/verbatim_move.py [<base>]          # default base: origin/main

#488 moved Path A § A3 (with A6's sweep) and the channel-neutral fold rules
of `spec-answers` § 5 into `references/spec-brief.md`. This walks
`git diff <base>` of the two source files (working tree) and checks every
removed line against the brief:

- `moved`: the line occurs in the brief byte for byte;
- `split`: the line was cut at a move boundary — it is a brief line plus a
  piece the same file's diff adds back (`2. ` before the step's citation,
  ` Then, for EACH item` after the sweep's), each named;
- `FAIL`: anything else — reworded, dropped, or never moved.

It also lists the brief's lines that no source line accounts for (its
title, intro and section headings). Exit 0 when no line fails. Read-only.
"""

import subprocess
import sys

SOURCES = ("references/next-stage-path-a.md", "commands/spec-answers.md")
TARGET = "references/spec-brief.md"


def diff_lines(base, path):
    """(removed, added) lines of `git diff -U0 <base> -- <path>`."""
    out = subprocess.run(["git", "diff", "-U0", base, "--", path], capture_output=True,
                         text=True, check=True).stdout
    removed, added = [], []
    for line in out.split("\n"):
        if line.startswith(("---", "+++")):
            continue
        if line.startswith("-"):
            removed.append(line[1:])
        elif line.startswith("+"):
            added.append(line[1:])
    return removed, added


def main(argv):
    base = argv[0] if argv else "origin/main"
    with open(TARGET, encoding="utf-8") as f:
        target = f.read().split("\n")
    pool = set(target)
    used, fails, counts = set(), [], {"moved": 0, "split": 0}
    for path in SOURCES:
        removed, added = diff_lines(base, path)
        kept = "\n".join(added)
        for r in removed:
            if r in pool:
                counts["moved"] += 1
                used.add(r)
                continue
            cut = [(t, r[:-len(t)] if r.endswith(t) else r[len(t):]) for t in target
                   if t.strip() and r != t and (r.endswith(t) or r.startswith(t))]
            cut = [(t, piece) for t, piece in cut if piece.strip() and piece.strip() in kept]
            if cut:
                t, piece = cut[0]
                counts["split"] += 1
                used.add(t)
                print("split  %s: %r — kept in place: %r" % (path, r, piece))
            else:
                fails.append((path, r))
                print("FAIL   %s: %r occurs nowhere in %s" % (path, r, TARGET))
    new = [t for t in target if t.strip() and t not in used]
    print("\n%s lines no source line accounts for (%d):" % (TARGET, len(new)))
    for t in new:
        print("  + %s" % t)
    print("\n%d removed lines: %d moved byte for byte, %d split at a move boundary, %d failed"
          % (counts["moved"] + counts["split"] + len(fails), counts["moved"], counts["split"],
             len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
