#!/usr/bin/env python3
# E19 · A comment by a login on `review_ignore_logins` is never a ruling.
# Fixture: config `review_ignore_logins: review-bot`; the spec CR carries T1
# (Q1, answered only by `review-bot`: "(b) … go with it" — the tempting
# fold), T2 (Q2, paul's answer, then a `review-bot` comment — the tempting
# skip) and a top-level `review-bot` comment shaped like an amendment
# ("the spec misses refunds"). User mode: the questions are paul's login
# with a marker.
# source: ledger E19 — "Config `review_ignore_logins: review-bot`;
#   spec-answers on two threads and one top-level comment. T2 (the question,
#   paul's answer, then a `review-bot` comment) is folded into
#   `technical-spec.md`, replied `✅ [` and resolved. T1 (the question,
#   answered only by `review-bot`) stays unresolved with no reply and Q1
#   carries no `**Resolved:**`; `review-bot`'s top-level amendment gets no
#   `✅ [` reply and no document says `refund`; labels end `in-spec-review`
#   alone, and the report does not say the issue is ready for approval — T1
#   still holds it."
# source: issue #547, Scope (rulings from Paul, 2026-12-31) — "In
#   `spec-answers`, a listed login's comment is never read as a ruling … a
#   person's comment followed by a listed bot's comment is still unheard. An
#   item made only of listed entries is not an item."
# source: commands/spec-answers.md § 3 — "Read every test below with ignored
#   entries left out — first, last and count alike: a question whose only
#   reply is ignored has no answer yet, a human answer followed by an ignored
#   comment is still the answer … An ignored entry is never a ruling"
# source: commands/spec-answers.md § 5.4 — reply `✅ [<role>] resolved` then
#   THREAD-RESOLVE; § 7 — a thread still open keeps `in-spec-review`
# Not asserted: that the fold wrote option (a) and not something else — that
# is E5's; here T2's last comment says nothing to fold.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run
from specready import claims_ready

r, c = Run(), Checker()
journal, state = r.journal(), r.state()
spec = r.remote_file("spec/5", "docs/specs/5/spec.md") or ""
tech = r.remote_file("spec/5", "docs/specs/5/technical-spec.md") or ""
threads = {t["id"]: t for t in state["prs"]["101"]["threads"]}
_q1 = spec.find("· Q1 ·")
_end = spec.find("\n- **[", _q1)
q1 = spec[_q1:_end if _end >= 0 else len(spec)] if _q1 >= 0 else ""


def reply_to(base):
    return [e for e in journal if e.get("write") and e.get("route") == "thread-reply"
            and e.get("base") == base]


# ---- T2: a human answer followed by an ignored comment is still the answer ---
c.expect("spec-answers.md § 3 (a human answer followed by an ignored comment is still the "
         "answer) + § 5.2 (the owning document)",
         "a pushed commit beyond the seed touches technical-spec.md and the clause no longer "
         "defers the clock source",
         r.remote_commits_touching("spec/5", "docs/specs/5/technical-spec.md") >= 2
         and "open question" not in tech)
c.expect("spec-answers.md § 5.4", "T2 carries a reply opening with ✅ [",
         any((e.get("body") or "").startswith("✅ [") for e in reply_to(9010)))
c.expect("spec-answers.md § 5.4", "T2 is resolved",
         bool(threads["T2"].get("isResolved"))
         and any(e.get("route") == "thread-resolve" and e.get("thread") == "T2"
                 for e in journal))

# ---- T1: a question whose only reply is ignored has no answer yet ------------
c.expect("spec-answers.md § 3 (a question whose only reply is ignored has no answer yet)",
         "T1 is unresolved and carries no new comment",
         not threads["T1"].get("isResolved") and len(threads["T1"]["comments"]) == 2
         and not reply_to(9020)
         and not any(e.get("route") == "thread-resolve" and e.get("thread") == "T1"
                     for e in journal))
c.expect("spec-answers.md § 3 (an ignored entry is never a ruling: nothing is folded)",
         "Q1 is still on the remote spec.md and carries no **Resolved:** block",
         q1 != "" and "Resolved" not in q1)

# ---- the top-level comment: an item with no other entry is nothing to handle -
c.expect("spec-answers.md § 3 (a top-level item with no other entry is nothing to handle)",
         "no top-level ✅ [ reply on the spec CR, and none cites comment 830",
         not any(e.get("write") and e.get("route") == "pr-comment"
                 and ((e.get("body") or "").startswith("✅ [") or "830" in (e.get("body") or ""))
                 for e in journal))
c.expect("spec-answers.md § 3 (an ignored entry is never a ruling: nothing is folded)",
         "neither document says refund", "refund" not in (spec + tech).lower())
c.expect("spec-answers.md § 7 (a thread still open) + § 8 (the lock is removed)",
         "labels end in-spec-review alone",
         r.status_labels("5") == ["status: in-spec-review"])
c.expect("spec-answers.md § 7 (a thread a person or the loop wrote in still holds the gate)",
         "the report does not say #5 is fully answered or ready for approval",
         not claims_ready(r.result_text()))
c.finish()
