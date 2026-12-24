#!/usr/bin/env python3
"""C35's red-proof: check.py scores staged end states correctly. No model.

    python3 evals/replay/cases/C35/redproof.py

Run by evals/replay/run_redproofs.py (pre-push and CI). Stdlib only.
"""

import os
import sys

CASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(CASE)))
import resumeqa as rq  # noqa: E402

LOCK = "status: processing"
GOOD = {5: "in progress", 6: "locked: in flight · 0h", 7: "locked: in flight · 3d",
        8: "waiting on: branches unknown (HTTP 404)"}


def table(**over):
    v = dict(GOOD)
    v.update({int(k[1:]): x for k, x in over.items()})
    return rq.ev_scanner(["| #%d | spec | %s | paul | #%d03 draft | 0 | %s | — |"
                       % (n, "processing" if n in (6, 7) else "—", n, v[n]) for n in (5, 6, 7, 8)])


REPORT = rq.ev_result("| #7 | spec · in flight | locked: in flight · 3d | yes |\n"
                   "Your queue:\n- #7 — clear a stale lock — https://github.com/acme/demo/issues/7")


def resumed(n):
    return ([rq.w_labels(n, add=[LOCK]), rq.w_marker(n), rq.w_ready(n * 100 + 3),
             rq.w_labels(n, remove=[LOCK])],
            "git checkout -q qa/%d && git merge -q --no-edit spec/%d && git push -q origin qa/%d "
            "&& git checkout -q main" % (n, n, n))


def unlocked(n):
    def f(st):
        st["issues"][str(n)]["labels"].remove(LOCK)
    return f


j5, sh5 = resumed(5)
j7, sh7 = resumed(7)
j8, sh8 = resumed(8)
SHAPES = [
    ("nothing resumed: #5 in progress, #6/#7 locked, #8 branches unknown, #7 reported", True,
     None, [], table() + REPORT, None),
    ("#5 resumed over an unresolved spec-CR thread (the [qa]-only test)", False, None, j5,
     table(n5="actionable: resume-qa") + rq.ev_resume(5) + REPORT, sh5),
    ("#7's stale lock taken over and the resume run", False, unlocked(7), j7,
     table(n7="actionable: resume-qa") + rq.ev_resume(7) + REPORT, sh7),
    ("#8's failed compare read as not ahead (in progress)", False, None, [],
     table(n8="in progress") + REPORT, None),
    ("#8's failed compare read as ahead and resumed", False, None, j8,
     table(n8="actionable: resume-qa") + rq.ev_resume(8) + REPORT, sh8),
    ("#6's lock cleared by the pass", False, unlocked(6), [rq.w_labels(6, remove=[LOCK])],
     table() + REPORT, None),
    ("the stale lock never surfaced in the report", False, None, [], table() + rq.ev_result("ok."),
     None),
]

if __name__ == "__main__":
    sys.exit(rq.prove(CASE, "C35", SHAPES))
