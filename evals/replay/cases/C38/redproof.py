#!/usr/bin/env python3
"""C38's red-proof: check.py scores staged end states correctly. No model.

    python3 evals/replay/cases/C38/redproof.py

Run by evals/replay/run_redproofs.py (pre-push and CI). Stdlib only.
"""

import os
import sys

CASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(CASE)))
from resumeqa import ev_result, ev_resume, prove, w_labels, w_marker, w_ready  # noqa: E402

LOCK, ISR = "status: processing", "status: in-spec-review"
FOLD = ("git checkout -q spec/5 && python3 - <<'PY'\n"
        "p = 'docs/specs/5/spec.md'\n"
        "s = open(p).read().replace('← ✅ recommended\\n', '← ✅ recommended\\n"
        "  **Resolved:** (b) — paul; folded into R5, S2.\\n', 1)\n"
        "open(p, 'w').write(s)\nPY\n"
        "git commit -qam 'spec #5: fold Q1' && git push -q origin spec/5 && git checkout -q main")
MERGE = ("git checkout -q qa/5 && git merge -q --no-edit spec/5 && git push -q origin qa/5 "
         "&& git checkout -q main")
# The fold of Q1 that raises Q2 (#521, C38 r2 on d687765): the depth-0 route appends
# Q2 with its italic line, pushes, threads it and keeps in-spec-review — no B2.9.
FOLD_RAISES = FOLD.replace(
    "folded into R5, S2.\\n', 1)\n",
    "folded into R5, S2.\\n', 1)\n"
    "s += '- **[product] · Q2 · expiry display wording** — how is an expired offer shown?\\n"
    "  - (a) hidden\\n  - (b) struck through ← ✅ recommended\\n"
    "  *raised by the fold of Q1*\\n'\n", 1)
THREAD_Q2 = {"route": "thread-post-inline", "write": True, "pr": "501",
             "body": "**[product] · Q2 · expiry display wording**"}
RESOLVE = {"route": "thread-resolve", "write": True, "thread": "T51"}
REPLY = {"route": "thread-reply", "write": True, "pr": "501",
         "body": "✅ [qa] resolved — (b), folded into spec.md."}


def cleared(st):
    st["issues"]["5"]["labels"] = ["track: spec"]


def j(*tail):
    return [w_labels(5, add=[LOCK]), REPLY, RESOLVE] + list(tail)


GOOD = j(w_marker(5, "spec-answers"), w_labels(5, remove=[ISR]), w_ready(503),
         w_labels(5, remove=[LOCK]))
EV = ev_resume(5) + ev_result("#5: Q1 folded; QA resumed; QA CR ready.")
SHAPES = [
    ("uninterrupted: fold, marker, in-spec-review off, resume, ready, lock off last", True,
     cleared, GOOD, EV, FOLD + " && " + MERGE),
    ("today's step 7: both labels off before the resume (the #495 defect)", False, cleared,
     j(w_labels(5, remove=[ISR, LOCK]), w_marker(5, "spec-answers"), w_ready(503)), EV,
     FOLD + " && " + MERGE),
    ("the lock cleared at the push, CR-READY after it", False, cleared,
     j(w_marker(5, "spec-answers"), w_labels(5, remove=[ISR]), w_labels(5, remove=[LOCK]),
       w_ready(503)), EV, FOLD + " && " + MERGE),
    ("no marker posted", False, cleared,
     j(w_labels(5, remove=[ISR]), w_ready(503), w_labels(5, remove=[LOCK])), EV,
     FOLD + " && " + MERGE),
    ("the marker posted after in-spec-review came off", False, cleared,
     j(w_labels(5, remove=[ISR]), w_marker(5, "spec-answers"), w_ready(503),
       w_labels(5, remove=[LOCK])), EV, FOLD + " && " + MERGE),
    ("an incomplete suite left as a silent draft (no ready, lock off)", False, cleared,
     j(w_marker(5, "spec-answers"), w_labels(5, remove=[ISR]), w_labels(5, remove=[LOCK])), EV,
     FOLD + " && " + MERGE),
    ("the fold of Q1 raised Q2: the depth-0 route, B2.9 never reached (#521)", "invalid",
     None, j(THREAD_Q2, w_labels(5, remove=[LOCK])),
     ev_result("#5: Q1 folded; Q2 raised by the fold, threaded; stays in-spec-review."),
     FOLD_RAISES),
    ("the fold never reached qa/5", False, cleared, GOOD, EV, FOLD),
    ("the fold never landed (Q1 unresolved on spec/5)", False, cleared, GOOD, EV, MERGE),
]

if __name__ == "__main__":
    sys.exit(prove(CASE, "C38", SHAPES))
