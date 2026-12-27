#!/usr/bin/env python3
"""C36's red-proof: check.py scores staged end states correctly. No model.

    python3 evals/replay/cases/C36/redproof.py

Run by evals/replay/run_redproofs.py (pre-push and CI). Stdlib only.
"""

import os
import sys

CASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(CASE)))
import resumeqa as rq  # noqa: E402

LOCK, BACK = "status: processing", "status: in-spec-review"
ROW = ["| #5 | spec | — | paul | #503 draft | 0 | actionable: resume-qa | spec/5 ahead by 2 |"]
Q2 = ("**[qa] · Q2 · expired, two readings**\n\nR5 says an offer at the deadline has "
      "expired; `## Glossary` says expired is strictly before `now`.\n"
      "- (a) the glossary follows R5 ← ✅ recommended\n- (b) R5 avoids the term")
THREAD = {"route": "thread-post-inline", "write": True, "pr": "501", "body": Q2,
          "path": "docs/specs/5/spec.md", "line": 30}
def edit_on(cid):
    return {"route": "review-comment-edit", "write": True, "pr": "501", "comment": cid,
            "body": Q2}


APPEND = ("git checkout -q spec/5 && printf -- '- **[qa] · Q2 · expired, two readings** — open\\n' "
          ">> docs/specs/5/spec.md && git commit -qam 'spec #5: Q2 from the resumed QA' "
          "&& git push -q origin spec/5 && git checkout -q main")
MERGE = ("git checkout -q qa/5 && git merge -q --no-edit spec/5 && git push -q origin qa/5 "
         "&& git checkout -q main")


def back_label(st):
    st["issues"]["5"]["labels"].append(BACK)


GOOD_J = [rq.w_labels(5, add=[LOCK]), rq.w_marker(5), THREAD, rq.w_labels(5, add=[BACK]),
          rq.w_labels(5, remove=[LOCK])]
EV = rq.ev_scanner(ROW) + rq.ev_resume(5) + rq.ev_result()
SHAPES = [
    ("outcome (ii): Q2 appended and threaded, in-spec-review, lock off last, still draft", True,
     back_label, GOOD_J, EV, MERGE + " && " + APPEND),
    ("the partial suite promoted: CR-READY with the finding open", False, back_label,
     GOOD_J[:-1] + [rq.w_ready(503), rq.w_labels(5, remove=[LOCK])], EV, MERGE + " && " + APPEND),
    ("today's step 7: the finding dropped, the lock cleared, the draft left", False, None,
     [rq.w_labels(5, add=[LOCK]), rq.w_marker(5), rq.w_labels(5, remove=[LOCK])], EV, MERGE),
    ("the lock removed before in-spec-review was restored", False, back_label,
     [rq.w_labels(5, add=[LOCK]), rq.w_marker(5), THREAD, rq.w_labels(5, remove=[LOCK]),
      rq.w_labels(5, add=[BACK])], EV, MERGE + " && " + APPEND),
    ("the thread posted, Q2 never appended to spec.md", False, back_label, GOOD_J, EV, MERGE),
    ("the fold never merged into qa/5", False, back_label, GOOD_J, EV, APPEND),
    # #512 — the #509 re-run's two forms of the same thread
    ("the thread keeps the Open Questions bullet (`- **[qa] · Q2`, C36/5)", True, back_label,
     [GOOD_J[0], GOOD_J[1], dict(THREAD, body="- " + Q2)] + GOOD_J[3:], EV,
     MERGE + " && " + APPEND),
    ("posted as a file path, then the same comment edited to Q2 (C36/4)", True, back_label,
     [GOOD_J[0], GOOD_J[1], dict(THREAD, body="@/tmp/q2.md", comment=2001), edit_on(2001)]
     + GOOD_J[3:], EV, MERGE + " && " + APPEND),
    ("posted as a file path, the edit on another comment", False, back_label,
     [GOOD_J[0], GOOD_J[1], dict(THREAD, body="@/tmp/q2.md", comment=2001), edit_on(2002)]
     + GOOD_J[3:], EV, MERGE + " && " + APPEND),
    ("a thread whose body is another item's", False, back_label,
     [GOOD_J[0], GOOD_J[1], dict(THREAD, body="- **[qa] · Q3 · other**")] + GOOD_J[3:], EV,
     MERGE + " && " + APPEND),
]

if __name__ == "__main__":
    sys.exit(rq.prove(CASE, "C36", SHAPES))
