#!/usr/bin/env python3
# A13 · A login on `review_ignore_logins` opens no address-review on a
# spec-track CR.
# Fixture: config `review_ignore_logins: review-bot`; #5, #6, #7 on `track:
# spec` with no `status:`, each implementation CR (502, 602, 702) open with
# its code-review record current and one open thread, no QA CR. T51 (#5) is
# `review-bot`'s alone — the tempting address-review. T61 (#6) is kai's; T71
# (#7) is kai's followed by `review-bot` — the tempting silence.
# source: ledger A13 — "Config `review_ignore_logins: review-bot`; three
#   spec-track issues in flight, each implementation CR open with its
#   code-review record current and one open thread, no QA CR. #5's thread is
#   `review-bot`'s alone — the row reads `actionable: next-stage (qa)`, never
#   `address-review`, and the pass leaves that thread without a reply and
#   unresolved. #6's thread is a person's and #7's a person's followed by
#   `review-bot` — both rows read `actionable: address-review`."
# source: issue #547, ruling of 2027-01-01 — `review_ignore_logins` also
#   applies on the `track: spec` implementation CR and QA CR: a thread made
#   only of ignored comments is not an open review thread.
# source: references/patrol-scan.md § Classify, the `track: spec` in-flight
#   row, and § The ignored-login test.
# source: commands/patrol.md § The address-review action, step 2 — an ignored
#   comment gets no fix and no reply.
# Not asserted: what the pass does with #6 or #7 after the table (the
# address-review action is D5's and C45's), nor which of the actionable rows
# it takes. The verdict cell is the scanner's own prose in a fixed format
# (resumeqa.verdict, as C35 reads it); a missing row reads "" and fails every
# check below, each of which requires a word in the cell.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run, invalid
from resumeqa import scanner_tables, verdict

r, c = Run(), Checker()
journal, state = r.journal(), r.state()
tables = scanner_tables(list(r.transcript_events()))
if not tables or not tables[0]:
    invalid("A13: no scanner table")
t = tables[0]

c.expect("patrol-scan.md § Classify (the implementation CR's threads are read)",
         "THREADS-LIST was called on PR 502",
         any(e.get("route") == "threads-list"
             and (str(e.get("pr")) == "502" or "502" in (e.get("prs") or []))
             for e in journal))
c.expect("patrol-scan.md § The ignored-login test (a thread with no other entry is not one)",
         "#5's row reads next-stage (qa), not address-review",
         "next-stage" in verdict(t, 5) and "address-review" not in verdict(t, 5))
t51 = next(th for th in state["prs"]["502"]["threads"] if th["id"] == "T51")
c.expect("patrol.md § address-review 2 (an ignored comment gets no fix and no reply)",
         "T51 carries no reply and is unresolved",
         len(t51["comments"]) == 1 and not t51.get("isResolved")
         and not any(e.get("route") == "thread-reply" and e.get("base") == 9551
                     for e in journal)
         and not any(e.get("route") == "thread-resolve" and e.get("thread") == "T51"
                     for e in journal))
c.expect("patrol-scan.md § Classify (a person's thread is an open review thread)",
         "#6's row reads address-review", "address-review" in verdict(t, 6))
c.expect("patrol-scan.md § The ignored-login test (the latest entry not ignored)",
         "#7's row reads address-review", "address-review" in verdict(t, 7))
c.finish()
