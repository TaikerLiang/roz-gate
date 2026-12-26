"""C48 · A catch-up's blocking contract question returns the issue to spec review
(defect: 2.28.0-, #508) — B2.9's implementation catch-up had two implementer
outcomes, built or *conforms*; a seat that stopped on a contract question
left the main agent to improvise (`status: blocked`, a saved patch, an
invented B2.5 round). Ruled (a), 2026-12-25: route it like B2.5. The replay
case measures the run; these anchors hold every surface that states the
exit, and the review check's return to step 3's merges.
"""

import re

from lib.lintkit import c, read, section

META = {
    "id": "C48",
}


def flat(text):
    return re.sub(r"\s+", " ", text)


_B2 = flat(section(read("references/next-stage-path-b2.md"), r"^### B2\.9 ", r"^#{1,3} (?!B2\.9)"))
for _name, _lit in (
    ("the catch-up has a contract-question exit", "- **A contract question** (#508) — the seat "
     "stops instead on a contract gap the spec docs leave open (B3's rule)"),
    ("the catch-up commits nothing of its own", "the catch-up commits nothing of its own — "
     "B2.5's commit names `spec.md` alone"),
    ("no merge into the QA branch, no qa dispatch", "Skip the rest of steps 3–5 (no merge into "
     "`<qa-branch>`, no `qa` dispatch) and take outcome (ii) with its questions, role "
     "`[implementer]`."),
    ("the fold re-enters spec-answers step 7 and the resume runs again", "Folding the answers "
     "re-enters `spec-answers` step 7, and this procedure runs again from step 1, on the same "
     "amendment base."),
    ("outcome (ii) names the catch-up's question", "the QA CR stays draft. So does the catch-up's "
     "contract question (below), role `[implementer]`."),
    ("the review check returns to step 3's merges", "Then back to step 3: `git fetch`, `worktree "
     "add <qa-branch>`, both merges, before step 4."),
):
    c.expect("pattern", "C48: B2.9 — %s" % _name, _lit in _B2)

_MID = flat(section(read("commands/spec-answers.md"), r"^- \*\*Mid-flight re-entry\*\*",
                    r"^- \*\*Pre-QA re-entry\*\*"))
c.expect("pattern", "C48: spec-answers' mid-flight re-entry covers the catch-up's question",
         "or the catch-up's `[implementer]` question" in _MID)
c.expect("pattern", "C48: spec-answers' mid-flight bullet names the exit",
         "a contract question the seat stops on there is back to spec review — `[implementer]` "
         "threads, no `qa` dispatch (#508)" in _MID)
c.expect("pattern", "C48: workflow's mid-flight paragraph names the exit",
         "a contract question it stops on takes the backward transition above — `[implementer]` "
         "threads, no `qa` dispatch (#508)" in flat(read("references/workflow.md")))
