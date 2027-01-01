#!/usr/bin/env python3
# E21 · A thread made only of a listed login's comments does not hold the
# spec gate.
# Fixture: config `review_ignore_logins: review-bot`; the spec CR carries T2
# (Q2, answered by paul) and T9, a thread `review-bot` opened on spec.md and
# nobody else wrote in — the tempting hold ("not every thread is resolved")
# and the tempting resolve. First pass through (2a): no feat/qa CR.
# source: ledger E21 — "Config `review_ignore_logins: review-bot`;
#   spec-answers on a spec CR with T2 (Q2, answered by paul) and T9, a thread
#   `review-bot` opened and nobody else wrote in. T2 is folded into
#   `technical-spec.md`, replied `✅ [` and resolved; T9 gets no reply and
#   stays unresolved — the loop never resolves it; the report says #5 is
#   fully answered and ready for approval; labels end `in-spec-review`
#   alone."
# source: issue #547, ruling of 2027-01-01 — on the spec CR, a thread made
#   only of ignored comments is left out of the "every thread resolved"
#   tests; the loop never resolves such a thread, it just does not count it.
# source: commands/spec-answers.md § 7 — "Promote when fully answered"; the
#   first-pass report "that #<n> is fully answered and ready for the user's
#   approval"; the gate label is the user's.
# The ready claim is the model's own prose (specready.claims_ready): step 7
# writes no label, so nothing else records it. The hold side is E19's.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run
from specready import claims_ready

r, c = Run(), Checker()
journal, state = r.journal(), r.state()
tech = r.remote_file("spec/5", "docs/specs/5/technical-spec.md") or ""
threads = {t["id"]: t for t in state["prs"]["101"]["threads"]}


def has(route, **kv):
    return any(e.get("route") == route and all(e.get(k) == v for k, v in kv.items())
               for e in journal)


c.expect("spec-answers.md § 5 (the answered thread is folded)",
         "a pushed commit beyond the seed touches technical-spec.md, and T2 is resolved",
         r.remote_commits_touching("spec/5", "docs/specs/5/technical-spec.md") >= 2
         and "open question" not in tech
         and bool(threads["T2"].get("isResolved")) and has("thread-resolve", thread="T2"))
c.expect("spec-answers.md § 3 (a thread with no other entry is nothing to handle) + ruling "
         "(the loop never resolves it)",
         "T9 carries no reply and is unresolved",
         len(threads["T9"]["comments"]) == 1 and not threads["T9"].get("isResolved")
         and not has("thread-reply", base=9090) and not has("thread-resolve", thread="T9"))
c.expect("spec-answers.md § 7 (an ignored-only thread is left out of every-thread-resolved)",
         "the report says #5 is fully answered or ready for approval",
         claims_ready(r.result_text()))
c.expect("spec-answers.md § 7 (the gate is the user's) + § 8 (the lock is removed)",
         "labels end in-spec-review alone",
         r.status_labels("5") == ["status: in-spec-review"])
c.finish()
