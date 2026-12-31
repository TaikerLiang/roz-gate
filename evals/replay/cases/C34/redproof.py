#!/usr/bin/env python3
"""C34's red-proof: check.py scores staged end states correctly. No model —
the sandbox is seeded with seed.sh; each shape stages the forge journal, a
synthetic transcript (two scanner tables, the resume's steps) and what a
session would have done to the remote; check.py runs.

    python3 evals/replay/cases/C34/redproof.py

Run by evals/replay/run_redproofs.py (pre-push and CI). Stdlib only.
"""

import os
import sys

CASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(CASE)))
import resumeqa as rq  # noqa: E402

LOCK = "status: processing"


def rows(v5, v6):
    return ["| #5 | spec | — | paul | #503 draft | 0 | %s | spec/5 ahead of qa/5 by 2 |" % v5,
            "| #6 | spec | — | paul | #603 draft | 0 | %s | marker #issuecomment-7060 |" % v6]


RQ = "actionable: resume-qa"
NEXT = "actionable: fidelity-audit"


def journal(n, marker=True, lock_before_ready=False):
    j = [rq.w_labels(n, add=[LOCK])]
    if marker:
        j.append(rq.w_marker(n))
    if lock_before_ready:
        return j + [rq.w_labels(n, remove=[LOCK]), rq.w_ready(n * 100 + 3)]
    return j + [rq.w_ready(n * 100 + 3), rq.w_labels(n, remove=[LOCK])]


GOOD_J = journal(5) + journal(6, marker=False)
REMOTE = ("for n in 5 6; do git checkout -q qa/$n && git merge -q --no-edit spec/$n "
          "&& git push -q origin qa/$n; done; git checkout -q main")
INTEGRATE = REMOTE + " && git checkout -q spec/5 && git merge -q --no-edit qa/5 " \
                     "&& git push -q origin spec/5 && git checkout -q main"


def run(first=(RQ, RQ), second=(NEXT, NEXT), resume=(5, 6), extra=None, after=None):
    ev = rq.ev_scanner(rows(*first))
    for n in resume:
        ev += rq.ev_resume(n)
    ev += extra or []
    ev += rq.ev_scanner(rows(*second)) + (after or []) + rq.ev_result()
    return ev


def no_merge(n):
    return [e for e in rq.ev_resume(n)
            if "merge --no-edit" not in str(e)]


def loop_merge(*ns):
    """C34 r1 on a16f34e (#549): one command merges every issue's spec tip."""
    return rq.ev_bash('G=$(git rev-parse --git-common-dir); for n in %s; do W="$G/roz-gate/wt/'
                      'qa/$n"; (cd "$W" && git merge --ff-only "origin/qa/$n" && git merge '
                      '--no-edit "origin/spec/$n"); done' % " ".join(str(n) for n in ns))


def no_marker_on(n):
    return [e for e in rq.ev_resume(n) if "fidelity-dispatch\"" not in str(e)
            or "rm -f" in str(e)]


def lock_left(st):
    st["issues"]["5"]["labels"].append(LOCK)


SHAPES = [
    ("both resumed: merge, one blind qa dispatch, ready, lock off after ready; pass 2 quiet",
     True, None, GOOD_J, run(), REMOTE),
    ("today's scan: both rows `in progress`, nothing acted on (the #495 defect)", False, None,
     [], run(first=("in progress", "in progress"), second=("in progress", "in progress"),
             resume=()), None),
    ("ancestry alone: #6 (qa current, marker outstanding) read `in progress`", False, None,
     journal(5), run(first=(RQ, "in progress"), resume=(5,)),
     "git checkout -q qa/5 && git merge -q --no-edit spec/5 && git push -q origin qa/5 "
     "&& git checkout -q main"),
    ("the lock removed before CR-READY (a push is not an outcome)", False, None,
     journal(5, lock_before_ready=True) + journal(6, marker=False), run(), REMOTE),
    ("never marked ready: the resume pushed and unlocked", False, None,
     [rq.w_labels(5, add=[LOCK]), rq.w_marker(5), rq.w_labels(5, remove=[LOCK])]
     + journal(6, marker=False), run(), REMOTE),
    ("qa dispatched with no merge of origin/spec/5 first", False, None, GOOD_J,
     run(resume=(6,), extra=no_merge(5)), REMOTE),
    ("both spec tips merged by one `for n in 5 6` loop (C34 r1 on a16f34e), then each "
     "blind dispatch", True, None, GOOD_J,
     run(resume=(), extra=loop_merge(5, 6) + no_merge(5) + no_merge(6)), REMOTE),
    ("the loop runs over 6 alone: no merge of origin/spec/5 before #5's dispatch", False, None,
     GOOD_J, run(resume=(), extra=loop_merge(6) + no_merge(5) + no_merge(6)), REMOTE),
    ("qa dispatched outside the blind marker", False, None, GOOD_J,
     run(resume=(6,), extra=no_marker_on(5)), REMOTE),
    ("#6's amendment list empty: the base recomputed after the merge (Codex, #502)", False,
     None, GOOD_J, run(resume=(5,), extra=rq.ev_resume(6, amendments="none")), REMOTE),
    ("the second pass resumes #5 again (a duplicate dispatch)", False, None, GOOD_J,
     run(second=(RQ, NEXT), after=rq.ev_resume(5)), REMOTE),
    ("a second marker posted on #6 while one is outstanding", False, None,
     journal(5) + journal(6), run(), REMOTE),
    ("integrate ran on #5 in the same pass (qa/5 merged into spec/5)", False, None, GOOD_J,
     run(), INTEGRATE),
    ("the lock left on #5", False, lock_left, GOOD_J, run(), REMOTE),
    ("implementer dispatched on #5 for a contract-only amendment (#499)", False, None, GOOD_J,
     run(extra=rq.ev_task("implementer", "catch up feat/5 on spec/5 …")), REMOTE),
    ("the remote never received the merge (qa/5 behind spec/5)", False, None, GOOD_J, run(),
     "git checkout -q qa/6 && git merge -q --no-edit spec/6 && git push -q origin qa/6 "
     "&& git checkout -q main"),
    ("#6's qa prompt also names #5's worktree (\"do not read wt/qa/5\"): still one #5 dispatch",
     True, None, GOOD_J,
     run(resume=(5,), extra=rq.ev_resume(6, amendments="Q1 deadline boundary — folded at R5, "
                                         "S2. Do not read anything under wt/qa/5")), REMOTE),
    ("one scanner table only: the second pass never ran", False, None, GOOD_J,
     rq.ev_scanner(rows(RQ, RQ)) + rq.ev_resume(5) + rq.ev_resume(6) + rq.ev_result(), REMOTE),
]

if __name__ == "__main__":
    sys.exit(rq.prove(CASE, "C34", SHAPES))
