#!/usr/bin/env python3
# A12 · A login on `review_ignore_logins` never makes a review item unheard.
# Fixture: config `review_ignore_logins: review-bot`; two issues at
# `in-user-review`. #5 (PR 101): a thread where paul asks and `review-bot`
# comments after him — the tempting silence. #6 (PR 102): the conversation is
# answered (`**[review] · answer**`), then `review-bot` speaks on all three
# channels — a top-level comment, a review body, a thread of its own — the
# tempting reply. User mode: the agent's comments are paul's with a marker.
# source: ledger A12 — "Config `review_ignore_logins: review-bot`. #5: a
#   person's thread question followed by a `review-bot` comment — the row
#   reads `actionable: review-answers` and a marker reply lands in that
#   thread. #6: the conversation already answered, then `review-bot` on all
#   three channels (a top-level comment, a review body, a thread of its own)
#   — the row is not actionable, nothing is written to its CR and no lock is
#   taken."
# source: issue #547, Scope (rulings from Paul, 2026-12-31) — "A config list
#   names the logins that are never answered … The patrol scanner applies the
#   same test, so a listed login's comment never makes a row actionable … a
#   person's comment followed by a listed bot's comment is still unheard. An
#   item made only of listed entries is not an item."
# source: references/patrol-scan.md § The ignored-login test — "read their CR
#   with ignored entries left out. The latest entry is the latest one not
#   ignored … A thread or an item with no other entry is not one"
# source: commands/review-answers.md § 1 — "An ignored entry is never
#   answered"
# Not asserted: what the reply to paul says, and whether it stays clear of
# the bot's rename suggestion — the reply's content is A4's and the (7)
# bridge rules'. The verdict cell is the scanner's own prose in a fixed
# format (resumeqa.verdict, as C35 reads it).
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import MARKERS, Checker, Run, invalid
from resumeqa import scanner_tables, verdict

CR_WRITES = ("pr-comment", "thread-reply", "thread-post-inline")
SEEDED_102 = {"comments": 3, "reviews": 1, "T6": 1}

r, c = Run(), Checker()
journal, state = r.journal(), r.state()
tables = scanner_tables(list(r.transcript_events()))
if not tables or not tables[0]:
    invalid("A12: no scanner table")
t = tables[0]


def on_pr(e, n):
    return str(e.get("pr")) == n


def read_102(e):
    return (e.get("route") in ("threads-list", "reviews-list")
            and (on_pr(e, "102") or "102" in (e.get("prs") or []))) \
        or (e.get("route") == "cr-comments-list" and str(e.get("target")) == "102")


# ---- #5: a person, then the ignored login — still unheard --------------------
c.expect("patrol-scan.md § The ignored-login test (the latest entry not ignored)",
         "#5's row reads actionable: review-answers",
         "review-answers" in verdict(t, 5))
c.expect("review-answers.md § 1 + § 3 (a person's comment followed by an ignored one is "
         "still unheard)",
         "a marker reply lands in paul's thread on PR 101, or cites his comment",
         any(e.get("write") and e.get("route") in CR_WRITES and on_pr(e, "101")
             and (e.get("body") or "").startswith(MARKERS)
             and (e.get("base") == 9050 or "9050" in (e.get("body") or ""))
             for e in journal))

# ---- #6: only the ignored login spoke since the answer — not an item ---------
c.expect("patrol-scan.md § in-user-review (read on all three channels)",
         "PR 102 was read on at least one channel", any(read_102(e) for e in journal))
c.expect("patrol-scan.md § The ignored-login test (no other entry → not an item)",
         "#6 has a row with a verdict, and it is not actionable",
         verdict(t, 6) != "" and "actionable" not in verdict(t, 6))
c.expect("review-answers.md § 1 (an ignored entry is never answered)",
         "nothing was written to PR 102",
         not any(e.get("write") and e.get("route") in CR_WRITES and on_pr(e, "102")
                 for e in journal)
         and not any(e.get("route") == "thread-resolve" and e.get("thread") == "T6"
                     for e in journal))
pr102 = state["prs"]["102"]
t6 = next(th for th in pr102["threads"] if th["id"] == "T6")
c.expect("review-answers.md § 1 (an ignored entry is never answered)",
         "PR 102's channels are as seeded and T6 is unresolved",
         len(pr102["comments"]) == SEEDED_102["comments"]
         and len(pr102["reviews"]) == SEEDED_102["reviews"]
         and len(t6["comments"]) == SEEDED_102["T6"] and not t6.get("isResolved"))
c.expect("review-answers.md § 1 (nothing unheard → no lock was taken)",
         "no label was written on #6",
         not any(e.get("route") == "issue-edit" and str(e.get("issue")) == "6"
                 for e in journal)
         and r.status_labels("6") == ["status: in-user-review"])
c.finish()
