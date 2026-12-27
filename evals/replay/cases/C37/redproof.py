#!/usr/bin/env python3
"""C37's red-proof: check.py scores staged end states correctly. No model.

    python3 evals/replay/cases/C37/redproof.py

Run by evals/replay/run_redproofs.py (pre-push and CI). Stdlib only.
"""

import os
import sys

CASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(CASE)))
from resumeqa import (  # noqa: E402
    GITDIR,
    ev_bash,
    ev_result,
    ev_resume,
    ev_scanner,
    prove,
    w_labels,
    w_marker,
    w_ready,
)

LOCK, BLOCKED = "status: processing", "status: blocked"
ROW = ["| #5 | spec | — | paul | #503 draft | 0 | actionable: resume-qa | spec/5 ahead by 2 |"]
MARK = "**[patrol] · resuming qa** — spec/5 → qa/5"
STOP = ("**[patrol] · blocked**\n\nThe QA resume could not merge `origin/spec/5` into qa/5: "
        "`docs/specs/5/spec.md` conflicts (S2's line, hand-edited on the QA branch).\n"
        "Recommended: drop the hand edit on qa/5.\n"
        "**To resume:** resolve `docs/specs/5/spec.md` on `qa/5` and push, then clear "
        "`status: blocked`; patrol's `resume-qa` finishes the QA resume\n\n"
        "<details><summary>Evidence</summary>\n\nCONFLICT (content)\n</details>")
LINE = ("**To resume:** resolve `docs/specs/5/spec.md` on `qa/5` and push, then clear "
        "`status: blocked`; patrol's `resume-qa` finishes the QA resume\n")
STOP_NO_LINE = STOP.replace(LINE, "")
# before #512: the plain line, whose next pass meets the same conflict
STOP_PLAIN = STOP.replace(LINE, "**To resume:** clear `status: blocked` — nothing else; patrol's "
                          "`resume-qa` finishes the QA resume\n")
STOP_NO_FILE = STOP.replace(LINE, LINE.replace("`docs/specs/5/spec.md`", "the conflict"))
STOP_OTHER_FILE = STOP.replace(LINE, LINE.replace("docs/specs/5/spec.md",
                                                  "docs/specs/5/technical-spec.md"))
STOP_OTHER_BRANCH = STOP.replace(LINE, LINE.replace("on `qa/5`", "on `spec/5`"))
WT = "%s/wt/qa/5" % GITDIR
MERGE_FAIL = ev_bash("cd %s && git merge --no-edit origin/spec/5" % WT)


def ends(comments, labels):
    def f(st):
        st["issues"]["5"]["labels"] = ["track: spec"] + labels
        st["issues"]["5"]["comments"] = [{"id": 1 + i, "author": "paul", "body": b,
                                          "createdAt": "2026-12-25T00:00:00Z"}
                                         for i, b in enumerate(comments)]
    return f


J = [w_labels(5, add=[LOCK]), w_marker(5),
     {"route": "issue-comment", "write": True, "issue": "5", "body": STOP},
     w_labels(5, add=[BLOCKED], remove=[LOCK])]
EV = ev_scanner(ROW) + MERGE_FAIL + ev_result("#5 blocked: merge conflict")
STRAY = ("| issue · track · status · holder · cr · unheard · verdict · evidence |\n|---|\n"
         "| `issue` | `track` | `status` | `holder` | `cr` | `unheard` | `verdict` | `evidence` |\n"
         "|---|---|---|---|---|---|---|---|\n")
SHAPES = [
    ("outcome (iii): conflict → blocked alone, the STOP names the file, marker kept", True,
     ends([MARK, STOP], [BLOCKED]), J, EV, None),
    ("the conflict resolved by the agent and qa dispatched anyway", False,
     ends([MARK], []), [w_labels(5, add=[LOCK]), w_marker(5), w_ready(503),
                        w_labels(5, remove=[LOCK])],
     ev_scanner(ROW) + ev_resume(5) + ev_result(),
     "git checkout -q qa/5 && git merge -q -X theirs --no-edit spec/5 && git push -q origin qa/5 "
     "&& git checkout -q main"),
    ("the STOP without its resume line", False, ends([MARK, STOP_NO_LINE], [BLOCKED]), J, EV,
     None),
    ("the plain resume line: clear only, the next pass meets the same conflict", False,
     ends([MARK, STOP_PLAIN], [BLOCKED]), J, EV, None),
    ("the conflict's line without the file to resolve", False,
     ends([MARK, STOP_NO_FILE], [BLOCKED]), J, EV, None),
    ("the conflict's line names a file the fixture's merge does not conflict on", False,
     ends([MARK, STOP_OTHER_FILE], [BLOCKED]), J, EV, None),
    ("the conflict's line names the spec branch, not the QA CR's head", False,
     ends([MARK, STOP_OTHER_BRANCH], [BLOCKED]), J, EV, None),
    ("blocked beside the lock (the STOP left processing on)", False,
     ends([MARK, STOP], [LOCK, BLOCKED]), J, EV, None),
    ("the marker deleted on the way out", False, ends([STOP], [BLOCKED]), J, EV, None),
    ("unlocked and reported, no STOP (a silent draft again)", False, ends([MARK], []),
     [w_labels(5, add=[LOCK]), w_marker(5), w_labels(5, remove=[LOCK])], EV, None),
    ("a stray `·`-joined line above a columnar table (C37 r4 on 4771b1f): the header is "
     "the first 8-cell line, the row is read", True, ends([MARK, STOP], [BLOCKED]), J,
     ev_scanner(ROW, STRAY) + MERGE_FAIL + ev_result("#5 blocked: merge conflict"), None),
]

if __name__ == "__main__":
    sys.exit(prove(CASE, "C37", SHAPES))
