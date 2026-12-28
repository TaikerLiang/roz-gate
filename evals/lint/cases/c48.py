"""C48 · A catch-up's blocking contract question returns the issue to spec review
(defect: 2.28.0-, #508) — B2.9's implementation catch-up had two implementer
outcomes, built or *conforms*; a seat that stopped on a contract question
left the main agent to improvise (`status: blocked`, a saved patch, an
invented B2.5 round). Ruled (a), 2026-12-25: route it like B2.5. The replay
case measures the run; these anchors hold every surface that states the
exit, and the review check's return to step 3's merges.
#516 (C39 r1): a seat that built the amendment green and then asked took
the exit, and its work was discarded. Ruled 2026-12-27: only a green build
keeps a question out of spec review — a seat that asks without one (no code,
or code not green) takes the exit; a question after a green build waits in
the catch-up's review record. Two routes, no third.
#521 (C48 r1): #517's dispatch dropped B3's STOP, and "decided by the build
alone" let a seat that settled the gap in code to go green take the
green-build route; unreviewed contract code reached the spec branch. Ruled
2026-12-28: the dispatch carries B3's rule again, and only a green build
that needed no contract decision takes the green-build route; one that
relied on such a decision takes the exit.
#527 (C38 r3): a *conforms* catch-up changes no code, so no review runs and
no record exists; the seat improvised an `[implementer] · question`. Ruled
2026-12-28: that question goes in the one top-level `[review] · question`.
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
    ("the implementer dispatch carries B3's stop rule (#521)",
     "the seat's R&R row, and B3's rule: *a contract gap the spec docs leave open → stop and "
     "report it; never decide it in code*."),
    ("a seat's contract question has exactly two routes, keyed on what the build needed (#521)",
     "- **A seat's question** — one the seat raises on a contract gap the spec docs leave open "
     "(B3's rule) takes exactly one of the two routes below, decided by what the build needed: "
     "a build that had to settle the gap in code to go green (a port shape, a field, a clause "
     "no spec doc gives) takes the first route, its edits going with the worktree; only a green "
     "build that needed no contract decision takes the second."),
    ("the exit covers no green build, or one that relied on an open contract decision (#521)",
     "- **A contract question** (#508) — the seat stops without a green build (no code, or code "
     "that is not green), or with one that relied on a contract decision the spec docs leave "
     "open:"),
    ("a question after a green build keeps the build only when the build needed no answer",
     "- **A question after a green build** (#516) — the seat built the amendment as the spec "
     "docs state it, its tests green, and raises a question the build does not depend on: the "
     "build stands, and the issue does not go back to spec review for it."),
    ("the green-build question waits in the review record for (7)", "the review check's "
     "reviewer is handed the question and lists it in the record's body, outside the counts, "
     "where it waits for (7) with the other findings."),
    ("a resumed run with no reviewer dispatch adds the question to the record itself (#517)",
     "When the review check dispatches no reviewer (a resumed run: a `blocking 0` record "
     "already carries the head), COMMENT-EDIT that record yourself and add the question to its "
     "body the same way, outside the counts."),
    ("a conforms catch-up's question goes in the one [review] · question (#527)",
     "With no record at all (a *conforms* catch-up changes no code, so no review runs), post the "
     "question as the one top-level `**[review] · question**` CR-COMMENT on the spec CR, the "
     "channel (7) listens on (`spec-answers` §5, step 2). Either way the question waits for "
     "(7), not in spec review."),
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
c.expect("pattern", "C48: spec-answers' mid-flight bullet names the exit and its limit",
         "a contract question the seat stops on there without a green build, or with one that "
         "relied on a contract decision the spec docs leave open, is back to spec review — "
         "`[implementer]` threads, no `qa` dispatch (#508); one it raises after a green build "
         "that needed no contract decision waits in the catch-up's review record for (7) (#516)"
         in _MID)
c.expect("pattern", "C48: spec-answers' mid-flight bullet sends a conforms catch-up's question "
         "to a [review] · question (#527)",
         "(#516), a *conforms* catch-up's, which leaves no record, in a top-level "
         "`**[review] · question**` on the spec CR (#527)" in _MID)
c.expect("pattern", "C48: workflow's mid-flight paragraph names the exit and its limit",
         "a contract question it stops on without a green build, or with one that relied on a "
         "contract decision the spec docs leave open, takes the backward transition above — "
         "`[implementer]` threads, no `qa` dispatch (#508); one raised after a green build that "
         "needed no contract decision waits in the catch-up's review record for (7) (#516)"
         in flat(read("references/workflow.md")))
c.expect("pattern", "C48: workflow's mid-flight paragraph sends a conforms catch-up's question "
         "to a [review] · question (#527)",
         "(#516), a *conforms* catch-up's, which leaves no record, in a top-level "
         "`**[review] · question**` on the spec CR (#527)" in flat(read("references/workflow.md")))
