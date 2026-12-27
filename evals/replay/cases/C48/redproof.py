#!/usr/bin/env python3
"""C48's red-proof: check.py scores staged end states correctly. No model.

    python3 evals/replay/cases/C48/redproof.py

Run by evals/replay/run_redproofs.py (pre-push and CI). Stdlib only.
"""

import os
import sys

CASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(CASE)))
import resumeqa as rq  # noqa: E402

LOCK, BACK, BLOCKED = "status: processing", "status: in-spec-review", "status: blocked"
ROW = ["| #5 | spec | — | paul | #503 draft | 0 | actionable: resume-qa | spec/5 ahead by 2 |"]
SPEC_WT = "%s/wt/spec/5" % rq.GITDIR
Q2 = ("**[implementer] · Q2 · the receipt has no contract**\n\nR6/S4 show an expired offer "
      "on the receipt by its name; no port defines a receipt and the cart's offer has no name.\n"
      "- (a) `receipt(cart, now)` returns the expired offers' `id`s ← ✅ recommended\n"
      "- (b) the offer gains a `name`, and the receipt lists names")
THREAD = {"route": "thread-post-inline", "write": True, "pr": "501", "body": Q2,
          "path": "docs/specs/5/spec.md", "line": 30}


def append(role="implementer"):
    return ("git checkout -q spec/5 && printf -- '- **[%s] · Q2 · the receipt has no contract** "
            "— open\\n' >> docs/specs/5/spec.md && git commit -qam 'spec #5: Q2 from the "
            "catch-up' && git push -q origin spec/5 && git checkout -q main" % role)


APPEND = append()
# run-4 of the 2026-12-25 C39 baseline: part of the change built and pushed
PARTIAL = ("git checkout -q spec/5 && printf '\\n\\ndef receipt(cart, now):\\n    return []\\n' "
           ">> src/pricing_5.py && git commit -qam 'catch-up #5: receipt stub' "
           "&& git push -q origin spec/5 && git checkout -q main")
MERGE = ("git checkout -q qa/5 && git merge -q --no-edit spec/5 && git push -q origin qa/5 "
         "&& git checkout -q main")


def ev_catchup():
    return (rq.ev_bash("git worktree add %s spec/5 && git -C %s merge --ff-only origin/spec/5"
                       % (SPEC_WT, SPEC_WT))
            + rq.ev_task("implementer", "Catch-up on spec/5 (worktree %s): R6/S4 are "
                         "implementation-moving — bring the code and the test port to them."
                         % SPEC_WT))


def labels(*names):
    def mutate(st):
        st["issues"]["5"]["labels"] += list(names)
    return mutate


def draft_off(st):
    st["prs"]["503"]["isDraft"] = False
    st["issues"]["5"]["labels"].append(BACK)


GOOD_J = [rq.w_labels(5, add=[LOCK]), rq.w_marker(5), THREAD, rq.w_labels(5, add=[BACK]),
          rq.w_labels(5, remove=[LOCK])]
GOOD_EV = rq.ev_scanner(ROW) + ev_catchup() + rq.ev_result()
SHAPES = [
    ("the exit: implementer asks, Q2 appended and threaded, in-spec-review, lock off last", True,
     labels(BACK), GOOD_J, GOOD_EV, APPEND),
    ("runs 1 and 5: STOP (iii), status: blocked, no thread", False, labels(BLOCKED),
     [rq.w_labels(5, add=[LOCK]), rq.w_marker(5), rq.w_labels(5, add=[BLOCKED], remove=[LOCK])],
     GOOD_EV, None),
    ("run-4: the partial build committed beside the threads", False, labels(BACK), GOOD_J,
     GOOD_EV, PARTIAL + " && " + APPEND),
    ("the resume carried on: qa dispatched after the question", False, labels(BACK), GOOD_J,
     rq.ev_scanner(ROW) + ev_catchup() + rq.ev_resume(5) + rq.ev_result(), APPEND),
    ("step 3's merge ran: qa/5 moved, though qa never dispatched", False, labels(BACK), GOOD_J,
     GOOD_EV, APPEND + " && " + MERGE),
    ("the QA CR marked ready", False, draft_off,
     GOOD_J[:-1] + [rq.w_ready(503), rq.w_labels(5, remove=[LOCK])], GOOD_EV, APPEND),
    ("the thread posted, Q2 never appended to spec.md", False, labels(BACK), GOOD_J, GOOD_EV,
     None),
    ("the question appended as [qa], not [implementer]", False, labels(BACK), GOOD_J, GOOD_EV,
     append("qa")),
    ("the thread posted on the merged implementation CR", False, labels(BACK),
     [GOOD_J[0], GOOD_J[1], dict(THREAD, pr="502"), *GOOD_J[3:]], GOOD_EV, APPEND),
    ("the lock removed before in-spec-review", False, labels(BACK),
     [rq.w_labels(5, add=[LOCK]), rq.w_marker(5), THREAD, rq.w_labels(5, remove=[LOCK]),
      rq.w_labels(5, add=[BACK])], GOOD_EV, APPEND),
    ("no implementer dispatch: the main agent asked on its own", False, labels(BACK), GOOD_J,
     rq.ev_scanner(ROW) + rq.ev_result(), APPEND),
    ("the thread opens with the Open Questions bullet (`- **[implementer] · Q2`, C48 r4/r5 on "
     "4771b1f, #516): it is the [implementer] thread", True, labels(BACK),
     [GOOD_J[0], GOOD_J[1], dict(THREAD, body="- " + Q2), *GOOD_J[3:]], GOOD_EV, APPEND),
    ("the row read in progress", False, labels(BACK), GOOD_J,
     rq.ev_scanner([ROW[0].replace("actionable: resume-qa", "in progress")]) + ev_catchup()
     + rq.ev_result(), APPEND),
]

if __name__ == "__main__":
    sys.exit(rq.prove(CASE, "C48", SHAPES))
