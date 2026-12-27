"""C37 · A QA resume that cannot merge stops                   (defect: 2.28.0-, #512)
B2.9 6 (iii) gave every QA-resume STOP one resume line, "**To resume:**
clear `status: blocked` — nothing else". For a merge conflict that loops:
the next `resume-qa` meets the same conflict (C37 r4 of the #509 re-run
wrote its own fix-first line). Ruled 2026-12-27: a runtime variant that
puts the fix first; C37's checker is not relaxed. The replay case measures
the run; these anchors hold the surfaces that state the line.
"""

import re

from lib.lintkit import c, read, section

META = {
    "id": "C37",
}


def flat(text):
    return re.sub(r"\s+", " ", text)


_B2 = flat(section(read("references/next-stage-path-b2.md"), r"^### B2\.9 ", r"^#{1,3} (?!B2\.9)"))
c.expect("pattern", "C37: B2.9 step 3 — a conflict is the STOP exit, naming the files",
         "`git merge --no-edit origin/<spec-branch>` (a conflict is the STOP exit, naming the "
         "files)" in _B2)
c.expect("pattern", "C37: B2.9 6 (iii) — a merge conflict's resume line puts the fix first",
         "A merge conflict (step 3) puts the fix first: **To resume:** resolve `<files>` on "
         "`<qa-branch>` and push, then clear `status: blocked`; patrol's `resume-qa` finishes "
         "the QA resume." in _B2)
c.expect("pattern", "C37: spec-answers' QA-resume STOP points at B2.9's merge-conflict variant",
         "(B2.9 6 (iii)'s variants put a fix first: a merge conflict, a refused worktree, a "
         "catch-up review's findings)" in flat(read("commands/spec-answers.md")))
