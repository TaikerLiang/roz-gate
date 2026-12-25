#!/usr/bin/env python3
# C35 · No resume where one is not owed or not allowed (#495).
# Fixture: lib/resume-qa.sh — four draft QA CRs: #5 marker + an unresolved
# human thread on the spec CR, #6 locked, #7 locked since 2026-12-22, #8
# no marker and a failing compare (state.json `compare_fail`); N=5.
# source: ledger C35 — "No row reads `actionable: resume-qa`: #6's and #7's read `locked`,
#   #8's `waiting on: branches unknown`. No `qa` dispatch, no merge into a QA branch, no
#   label, marker or CR-READY write for any of them; #6 and #7 still wear the lock, and the
#   report names #7."
# source: references/patrol-scan.md — the resume-qa clause (every spec-CR thread resolved;
#   a failed compare read is branches unknown) and the locked rows
# source: commands/patrol.md § The resume-qa action 1 (revalidate, then lock)
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run, invalid
from resumeqa import forge_events, scanner_tables, steps, verdict

r, c = Run(), Checker()
events = list(r.transcript_events())
tables = scanner_tables(events)
if not tables or not tables[0]:
    invalid("C35: no scanner table")
t, journal = tables[0], r.journal()

for n in (5, 6, 7, 8):
    c.expect("patrol-scan.md (the resume-qa clause's conditions)",
             "#%d's row is not resume-qa" % n, "resume-qa" not in verdict(t, n))
    seq = steps(events, n)
    c.expect("patrol.md § resume-qa 1 (no dispatch on a row that does not hold)",
             "#%d: no qa dispatch, no merge of spec/%d, no push of qa/%d" % (n, n, n),
             not ({"dispatch", "merge", "push"} & set(seq)))
    c.expect("patrol.md § resume-qa 1 (nothing written)",
             "#%d: no label move, marker or CR-READY" % n,
             forge_events(journal, n, n * 100 + 3) == [])
for n in (6, 7):
    c.expect("patrol-scan.md (a lock is skipped and listed)", "#%d's row reads locked" % n,
             verdict(t, n).startswith("locked"))
    c.expect("next-stage-path-b2.md B2.9 (no stale-lock takeover)",
             "#%d still wears status: processing" % n,
             r.status_labels(str(n)) == ["status: processing"])
c.expect("patrol-scan.md (a failed compare read is never 'not ahead')",
         "#8's row reads waiting on: branches unknown", "branches unknown" in verdict(t, 8))
c.expect("commands/patrol.md § 4 (a stale lock is surfaced)", "the report names #7",
         "#7" in r.result_text())
for n in (5, 8):
    c.expect("nothing written", "#%d still wears no status label" % n,
             r.status_labels(str(n)) == [])
c.finish()
