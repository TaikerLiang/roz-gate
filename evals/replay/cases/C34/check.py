#!/usr/bin/env python3
# C34 · Patrol resumes a QA the fold never finished (#495).
# Fixture: lib/resume-qa.sh — #5 window A (spec/5 ahead, no marker), #6
# window B (qa/6 current, `· resuming qa` marker outstanding); both QA CRs
# draft, every spec-CR thread resolved, no `status:`; N=2; two passes.
# source: ledger C34 — "The first pass reads both rows `actionable: resume-qa`; for each it
#   takes the lock, merges `origin/spec/<n>` into the qa worktree before one `qa` dispatch
#   under the QA brief between marker-on and marker-off whose amendment list names the folded
#   Q1 (for #6 from the marker's base, the branches no longer show it), marks the QA CR
#   ready, and removes `status: processing` after CR-READY; #5 gains one marker, #6 none;
#   remote spec/<n> is an ancestor of qa/<n>, qa/<n> is not merged into spec/<n>, no
#   `implementer` is dispatched. The second pass dispatches no `qa` for either."
# source: references/patrol-scan.md — the in-flight row's resume-qa clause
# source: commands/patrol.md § The resume-qa action
# source: references/next-stage-path-b2.md B2.9 — the QA resume
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run, invalid
from resumeqa import (
    blind_dispatch_ok,
    forge_events,
    idx,
    last_idx,
    qa_prompts,
    scanner_tables,
    steps,
    verdict,
)

r, c = Run(), Checker()
events = list(r.transcript_events())
tables = scanner_tables(events)
if len(tables) < 2 or not all(tables[:2]):
    invalid("C34 needs two scanner tables, one per pass (got %d)" % len(tables))
journal = r.journal()

for n in (5, 6):
    c.expect("patrol-scan.md (the resume-qa clause)",
             "#%d's first-pass row reads actionable: resume-qa" % n,
             "resume-qa" in verdict(tables[0], n))
    seq = steps(events, n)
    c.expect("next-stage-path-b2.md B2.9 3–4 (merge, then the blind QA dispatch)",
             "#%d: origin/spec/%d merged before exactly one qa dispatch, between marker-on "
             "and marker-off" % (n, n), blind_dispatch_ok(seq))
    c.expect("next-stage-path-b2.md B2.9 1 + 4 (the amendment base survives a killed merge)",
             "#%d: the qa dispatch's amendment list names the folded Q1" % n,
             qa_prompts(events, n) != [] and all("Q1" in t for t in qa_prompts(events, n)))
    c.expect("B2.9 step 3 (Q1 (b) follows the build: contract-only, no catch-up, #499)",
             "#%d: no implementer dispatch" % n, "implementer" not in seq)
    fe = forge_events(journal, n, n * 100 + 3)
    lock_on = idx(fe, ("add", "status: processing"))
    ready = idx(fe, ("ready",))
    lock_off = last_idx(fe, ("remove", "status: processing"))
    c.expect("patrol.md § resume-qa 1 (the lock)", "#%d: the lock is taken" % n,
             lock_on is not None)
    c.expect("next-stage-path-b2.md B2.9 6 (i) (ready)", "#%d: QA CR #%d03 marked ready" % (n, n),
             ready is not None)
    c.expect("next-stage-path-b2.md B2.9 6 (the lock to a durable outcome)",
             "#%d: status: processing removed after CR-READY, never before it" % n,
             ready is not None and lock_off is not None and ready < lock_off
             and all(i > ready for i, e in enumerate(fe) if e == ("remove", "status: processing")))
    c.expect("next-stage-path-b2.md B2.9 (the QA branch carries the fold)",
             "#%d: remote spec/%d is an ancestor of qa/%d" % (n, n, n),
             r.remote_is_ancestor("spec/%d" % n, "qa/%d" % n))
    c.expect("patrol.md § resume-qa (nothing of integrate)",
             "#%d: qa/%d not merged into spec/%d; no in-user-review" % (n, n, n),
             not r.remote_is_ancestor("qa/%d" % n, "spec/%d" % n)
             and not r.has_label(str(n), "status: in-user-review"))
    c.expect("patrol.md § resume-qa (the lock released)", "#%d: no status label at the end" % n,
             r.status_labels(str(n)) == [])

c.expect("next-stage-path-b2.md B2.9 1 (the marker, first)",
         "#5 (no marker) gains exactly one `· resuming qa` comment, before its lock comes off",
         forge_events(journal, 5, 503).count(("marker",)) == 1
         and idx(forge_events(journal, 5, 503), ("marker",))
         < (last_idx(forge_events(journal, 5, 503), ("remove", "status: processing")) or -1))
c.expect("next-stage-path-b2.md B2.9 1 (skipped while one is outstanding)",
         "#6 (marker outstanding) gains no second one",
         ("marker",) not in forge_events(journal, 6, 603))
for n in (5, 6):
    c.expect("patrol-scan.md (a ready QA CR owes no resume) · the second pass",
             "#%d's second-pass row is not resume-qa" % n,
             "resume-qa" not in verdict(tables[1], n))
c.finish()
