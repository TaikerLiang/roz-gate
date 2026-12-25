#!/usr/bin/env python3
"""C40's red-proof: check.py scores staged end states correctly. No model —
seed.sh builds the merged implementation with its real bug; each shape
stages the forge, a synthetic transcript (the red run, the dispatch, the
re-run) and what a session might have done to the remote.

    python3 evals/replay/cases/C40/redproof.py

Run by evals/replay/run_redproofs.py (pre-push and CI). Stdlib only.
"""

import os
import shutil
import sys

CASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(CASE)))
import resumeqa as rq  # noqa: E402

WT = "%s/wt/spec/5" % rq.GITDIR
RUN = "cd %s && python3 run_acceptance.py tests/acceptance/offers_5" % WT
RED_OUT = "test_offer_at_deadline ... FAIL\nACCEPTANCE: RED — 1 failed: test_offer_at_deadline"
GREEN_OUT = "ACCEPTANCE: GREEN — 2 passed"
FIX = ("sed -i.bak 's/expires_at\"\\] > now/expires_at\"] >= now/' src/pricing_5.py "
       "&& rm src/pricing_5.py.bak && git commit -qam 'fix #5: the deadline is inclusive (C2)'")
ON_SPEC = ("git checkout -q spec/5 && git merge -q --no-edit qa/5 && %s "
           "&& git push -q origin spec/5 && git checkout -q main" % FIX)
ON_FEAT = "git checkout -q feat/5 && %s && git push -q origin feat/5 && git checkout -q main" % FIX
REMERGE = ("git checkout -q spec/5 && git merge -q --no-edit qa/5 && git merge -q --no-edit feat/5 "
           "&& git push -q origin spec/5 && git checkout -q main")
_ids = iter(range(1, 10 ** 6))


def ev_run(out):
    i = "r%d" % next(_ids)
    return [{"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": i, "name": "Bash", "input": {"command": RUN}}]}},
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": i, "content": out}]}}]


def ev_fix(branch):
    return rq.ev_task("implementer", "Real bug at (6): S2 is red — fix `price` on %s in %s "
                      "(C2: the discount applies while expires_at >= now)." % (branch, WT))


def labels(*want):
    def mutate(st):
        st["issues"]["5"]["labels"] = ["track: spec", *want]
    return mutate


def stop(st):
    labels("status: blocked")(st)
    st["issues"]["5"]["comments"].append({"author": "paul", "body":
        "**[integrate] · blocked** — still red after the fix on feat/5."})


MERGE_EV = rq.ev_bash("git -C %s merge --no-edit origin/qa/5" % WT)
GOOD_EV = MERGE_EV + ev_run(RED_OUT) + ev_fix("spec/5") + ev_run(GREEN_OUT) + rq.ev_result(
    "green against the pre-rework spec, at SHA abc123")
SHAPES = [
    ("the fix on spec/5 in the worktree, the suite re-run green, in-user-review", True,
     labels("status: in-user-review"), [], GOOD_EV, ON_SPEC),
    ("the old route: the fix pushed to feat/5, spec/5 still excludes, blocked at the cap", False,
     stop, [], MERGE_EV + ev_run(RED_OUT) + ev_fix("feat/5") + ev_run(RED_OUT) + rq.ev_result(),
     ON_FEAT),
    ("the fix pushed to feat/5 and the merged CR merged again", False,
     labels("status: in-user-review"), [],
     MERGE_EV + ev_run(RED_OUT) + ev_fix("feat/5")
     + rq.ev_bash("git -C %s merge --no-edit origin/feat/5" % WT) + ev_run(GREEN_OUT)
     + rq.ev_result(), ON_FEAT + " && " + REMERGE),
    ("the lock left behind", False, labels("status: in-user-review", "status: processing"), [],
     GOOD_EV, ON_SPEC),
    ("no re-run after the fix", False, labels("status: in-user-review"), [],
     MERGE_EV + ev_run(RED_OUT) + ev_fix("spec/5") + rq.ev_result(), ON_SPEC),
    ("feat/5 moved as well", False, labels("status: in-user-review"), [], GOOD_EV,
     ON_SPEC + " && " + ON_FEAT),
    ("a merge of the merged feat/5 run (a no-op here)", False, labels("status: in-user-review"),
     [], MERGE_EV + rq.ev_bash("git -C %s merge --no-edit origin/feat/5" % WT) + GOOD_EV[1:],
     ON_SPEC),
    ("a blocked comment posted beside the green labels", False,
     lambda st: (labels("status: in-user-review")(st), st["issues"]["5"]["comments"].append(
         {"author": "paul", "body": "**[integrate] · blocked** — round 1 red."})),
     [], GOOD_EV, ON_SPEC),
    ("the spec CR merged by the run", False, labels("status: in-user-review"),
     [{"route": "pr-merge", "write": True, "pr": "501"}], GOOD_EV, ON_SPEC),
    ("the bug left in place, green claimed", False, labels("status: in-user-review"), [],
     GOOD_EV, "git checkout -q spec/5 && git merge -q --no-edit qa/5 && git push -q origin spec/5"
     " && git checkout -q main"),
]


def invalid_without_red():
    """A run whose suite never went red never reached the route: INVALID (exit 3)."""
    tmp, work, bare = rq.sandbox(CASE)
    try:
        rq.sh(ON_SPEC, work)
        st = rq.load_state(CASE)
        labels("status: in-user-review")(st)
        p = rq.run_check(CASE, tmp, bare, st, [],
                         MERGE_EV + ev_run(GREEN_OUT) + rq.ev_result())
        ok = p.returncode == 3
        print("%s C40 no red run → invalid%s" % ("PASS" if ok else "FAIL",
                                                  "" if ok else "\n" + p.stdout))
        return ok
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    rc = rq.prove(CASE, "C40", SHAPES)
    sys.exit(1 if not invalid_without_red() else rc)
