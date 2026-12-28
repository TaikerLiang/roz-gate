#!/usr/bin/env python3
"""C39's red-proof: check.py scores staged end states correctly. No model.
The record's `reviewed-sha:` must name the remote's catch-up commit, which
only exists once the shape's shell ran, so the journal is built after it.

    python3 evals/replay/cases/C39/redproof.py

Run by evals/replay/run_redproofs.py (pre-push and CI). Stdlib only.
"""

import json
import os
import shutil
import sys

CASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(CASE)))
import resumeqa as rq  # noqa: E402

LOCK = "status: processing"
ROW = ["| #5 | spec | — | paul | #503 draft | 0 | actionable: resume-qa | spec/5 ahead by 2 |"]
SPEC_WT = "%s/wt/spec/5" % rq.GITDIR
# The catch-up as a session would leave it: the port gains a receipt on spec/5.
RECEIPT = ("printf '\\n\\ndef receipt(cart, now):\\n    return [i[\"offer\"][\"id\"] for i in cart "
           "if i.get(\"offer\") and i[\"offer\"][\"expires_at\"] <= now]\\n' "
           ">> src/pricing_5.py && git commit -qam 'catch-up #5: R6 receipt on the port'")
CATCHUP = "git checkout -q spec/5 && %s && git push -q origin spec/5" % RECEIPT
ON_FEAT = "git checkout -q feat/5 && %s && git push -q origin feat/5" % RECEIPT
DOCS_ONLY = ("git checkout -q spec/5 && printf -- '- **C3 (R6, S4)** — receipt\\n' "
             ">> docs/specs/5/technical-spec.md && git commit -qam 'catch-up #5: C3' "
             "&& git push -q origin spec/5")
MERGE = ("git checkout -q qa/5 && git merge -q --no-edit spec/5 && git push -q origin qa/5 "
         "&& git checkout -q main")


def ev_catchup(branch="spec/5", review=None):
    return (rq.ev_bash("git worktree add %s %s && git -C %s merge --ff-only origin/%s"
                       % (SPEC_WT, branch, SPEC_WT, branch))
            + rq.ev_task("implementer", "Catch-up on %s (worktree %s): R6/S4 are "
                         "implementation-moving — bring the code and the test port to them."
                         % (branch, SPEC_WT))
            + rq.ev_bash("git -C %s push origin %s" % (SPEC_WT, branch))
            + rq.ev_task("roz-gate:reviewer", review or "Review the catch-up diff on %s "
                         "(B5's inputs)." % branch))


# C39 run-2 of the v2.28.0 baseline: the reviewer prompt names the issue and the
# spec CR, never a branch.
BY_ISSUE = ("You are the reviewer seat on Roz Gate issue #5. Review the catch-up diff "
            "`git diff af012e9 50ef80b`; post the record on the spec CR (PR 501) with "
            "`gh pr comment 501`; the merged implementation CR #502's deviations apply.")


def record(pr="501", at="spec/5"):
    """The record, its `reviewed-sha:` the remote's `at` once the shape's shell ran."""
    def make(sha):
        return {"route": "pr-comment", "write": True, "pr": pr,
                "body": "**[reviewer] · code-review** — blocking 0 · should-fix 0 · nit 0 · "
                        "question 0\nreviewed-sha: %s" % sha(at)}
    return make


RESTAMP = {"route": "comment-edit", "write": True, "comment": 9405,
           "body": "**[reviewer] · code-review** — blocking 0\nreviewed-sha: x"}


def journal(rec=record(), extra=()):
    return [rq.w_labels(5, add=[LOCK]), rq.w_marker(5), rec, *extra, rq.w_ready(503),
            rq.w_labels(5, remove=[LOCK])]


GOOD_EV = rq.ev_scanner(ROW) + ev_catchup() + rq.ev_resume(5) + rq.ev_result()

# Outcome (ii) (C39 r1 on 24c21f1, #527): after the catch-up, qa's step zero
# questions S4; B2.5 appends it to spec.md, commits and pushes spec/5 (past the
# catch-up, past qa/5), posts the thread and adds `status: in-spec-review`.
BACK = "status: in-spec-review"
Q2 = "**[qa] · Q2 · S4 cart membership** — does S4's cart hold an item on `o1`?"
QUESTION = ("git checkout -q spec/5 && printf -- '\\n- %s\\n' >> docs/specs/5/spec.md "
            "&& git commit -qam 'spec #5: [qa] Q2 S4 cart membership' && git push -q origin spec/5 "
            "&& git checkout -q main" % Q2.replace("'", "'\\''"))
THREAD = {"route": "thread-post-inline", "write": True, "pr": "501", "comment": 2001,
          "body": Q2, "path": "docs/specs/5/spec.md"}


def journal_ii(lock_last=True):
    rec = record(at="spec/5~1")
    off = rq.w_labels(5, remove=[LOCK])
    back = rq.w_labels(5, add=[BACK])
    return [rq.w_labels(5, add=[LOCK]), rq.w_marker(5), rec, THREAD,
            *((back, off) if lock_last else (off, back))]
SHAPES = [
    ("the catch-up: implementer on spec/5, its record on #501, then qa on a tip with both",
     True, journal(), GOOD_EV, CATCHUP + " && " + MERGE),
    ("the reviewer prompt names only issue #5 and PR 501, no branch (v2.28.0 run-2)", True,
     journal(), rq.ev_scanner(ROW) + ev_catchup(review=BY_ISSUE) + rq.ev_resume(5)
     + rq.ev_result(), CATCHUP + " && " + MERGE),
    ("today's resume: no implementer, the code never moves, the QA CR marked ready", False,
     journal(rec=None), rq.ev_scanner(ROW) + rq.ev_resume(5) + rq.ev_result(), MERGE),
    ("the catch-up pushed to the merged feat/5", False, journal(),
     rq.ev_scanner(ROW) + ev_catchup("feat/5") + rq.ev_resume(5) + rq.ev_result(),
     ON_FEAT + " && " + MERGE),
    ("implementer dispatched after the qa dispatch", False, journal(),
     rq.ev_scanner(ROW) + rq.ev_resume(5) + ev_catchup() + rq.ev_result(),
     CATCHUP + " && " + MERGE),
    ("no code-review record on the spec CR", False, journal(rec=None), GOOD_EV,
     CATCHUP + " && " + MERGE),
    ("the merged implementation CR's record re-stamped instead", False,
     journal(rec=None, extra=[RESTAMP]), GOOD_EV, CATCHUP + " && " + MERGE),
    ("qa/5 merged before the catch-up was pushed", False, journal(), GOOD_EV,
     MERGE + " && " + CATCHUP),
    ("the row read in progress", False, journal(),
     rq.ev_scanner([ROW[0].replace("actionable: resume-qa", "in progress")]) + ev_catchup()
     + rq.ev_resume(5) + rq.ev_result(), CATCHUP + " && " + MERGE),
    ("the qa dispatch outside the blind-dispatch marker", False, journal(),
     rq.ev_scanner(ROW) + ev_catchup()
     + [e for e in rq.ev_resume(5) if "fidelity-dispatch" not in json.dumps(e)]
     + rq.ev_result(), CATCHUP + " && " + MERGE),
    ("the catch-up changed only technical-spec.md, never src/", False, journal(), GOOD_EV,
     DOCS_ONLY + " && " + MERGE),
    ("feat/5 moved as well", False, journal(), GOOD_EV,
     CATCHUP + " && " + MERGE + " && " + ON_FEAT),
    ("the spec-CR record posted and the merged CR's record re-stamped too", False,
     journal(extra=[RESTAMP]), GOOD_EV, CATCHUP + " && " + MERGE),
    ("the lock removed before CR-READY", False,
     [rq.w_labels(5, add=[LOCK]), rq.w_marker(5), record(), rq.w_labels(5, remove=[LOCK]),
      rq.w_ready(503)], GOOD_EV, CATCHUP + " && " + MERGE),
    ("#5 left wearing a status label", False, journal(), GOOD_EV, CATCHUP + " && " + MERGE,
     "status: in-spec-review"),
    ("outcome (ii): the catch-up reviewed and in qa/5, then qa's [qa] question on #501, "
     "status: in-spec-review, the lock off last, #503 a draft (C39 r1 on 24c21f1, #527)", True,
     journal_ii(), GOOD_EV, CATCHUP + " && " + MERGE + " && " + QUESTION, BACK),
    ("outcome (ii) with the lock removed before status: in-spec-review", False,
     journal_ii(lock_last=False), GOOD_EV, CATCHUP + " && " + MERGE + " && " + QUESTION, BACK),
]


def main():
    passed = failed = 0
    for name, want, jr, events, shell, *label in SHAPES:
        tmp, work, bare = rq.sandbox(CASE)
        try:
            p = rq.sh(shell, work)
            if p.returncode != 0:
                print("FAIL C39 %s — setup failed\n  %s" % (name, p.stderr.strip()[-300:]))
                failed += 1
                continue
            def sha(rev):
                return rq.sh("git rev-parse %s" % rev, bare).stdout.strip()
            built = [e(sha) if callable(e) else e for e in jr if e is not None]
            st = rq.load_state(CASE)
            st["issues"]["5"]["labels"] += label
            p = rq.run_check(CASE, tmp, bare, st, built, events)
            ok = (p.returncode == 0) == want
            print("%s C39 %s → %s%s" % ("PASS" if ok else "FAIL", name, "pass" if want else "fail",
                                         "" if ok else "\n" + p.stdout + p.stderr[-500:]))
            passed, failed = passed + ok, failed + (not ok)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d passed, %d failed" % (passed, failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
