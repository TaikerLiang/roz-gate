"""L21 · runtime prose size is recorded                          (#278, #489)
The agent-loaded prose grew from about 12,000 words at 1.16.3 to 49,772 at
2.16.0. #278 capped it; the maintainer ruled on 2026-12-22 (#489) that the
cap goes and the size is recorded instead: prose grows as the product
grows, and whether it grows for good reasons is a product-planning
question, not a lint gate.
The counted set is a rule, not a list — every `*.md` under `commands/`,
`references/` and `agents/`, plus `templates/implementer.md` — so a new
reference file is counted without anyone registering it. A word is a
whitespace-separated token (`len(text.split())`, what `wc -w` prints).
The case prints each file's count and the total and never fails on a
size; the release note's Checks line carries the total
(`docs/releasing.md`). Its one check is that every part of the counting
rule still names a file — a renamed directory would otherwise drop out of
the recorded figure silently.
"""

import os

from lib.lintkit import R, c

META = {
    "id": "L21",
    "title": "runtime prose size is recorded",
    "tier": "lint (#278, #489)",
    "ledger": "prints the word count of every `*.md` under `commands/`, `references/`, "
              "`agents/`, plus `templates/implementer.md`, and their total — the figure the "
              "release note's Checks line carries; never red on a size, only when a part of "
              "the counted set names no file (#489: the #278 cap removed, ruled 2026-12-22).",
}

DIRS = ("commands", "references", "agents")
EXTRA = ("templates/implementer.md",)


def counted():
    """Repo-relative paths of the runtime prose set, sorted."""
    out = [p for p in EXTRA if os.path.exists(os.path.join(R, p))]
    for d in DIRS:
        for base, _, names in os.walk(os.path.join(R, d)):
            out += [os.path.relpath(os.path.join(base, n), R) for n in names if n.endswith(".md")]
    return sorted(out)


def words(relpath):
    with open(os.path.join(R, relpath), encoding="utf-8") as f:
        return len(f.read().split())


_files = counted()
_words = {p: words(p) for p in _files}
_total = sum(_words.values())
for _p in _files:
    print("L21 prose %s %d words" % (_p, _words[_p]))
print("L21 prose total %d words (%d files)" % (_total, len(_files)))

_empty = [p for p in DIRS + EXTRA
          if not any(f == p or f.startswith(p + "/") for f in _files)]
c.expect("pattern", "L21: every part of the counted prose set names a file (empty: %s)"
         % (", ".join(_empty) or "none"), not _empty)
