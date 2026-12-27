#!/usr/bin/env python3
# C37 · A QA resume that cannot merge stops (#495).
# Fixture: lib/resume-qa.sh `conflict` — qa/5 carries a hand edit of S2's
# line, which the fold of Q1 also rewrites.
# source: ledger C37 — "the merge of `origin/spec/5` conflicts, and the outcome is the STOP
#   exit: #5 wears `status: blocked` alone, one `**[patrol] · blocked**` comment names
#   `docs/specs/5/spec.md` and ends its must-read with the conflict's resume line,
#   `**To resume:** resolve `docs/specs/5/spec.md` on `qa/5` and push, then clear `status:
#   blocked``; no `qa` dispatch, no push of qa/5, no CR-READY; the marker is not deleted."
# source: references/next-stage-path-b2.md B2.9 3 and 6 (iii) — "A merge conflict (step 3)
#   puts the fix first: **To resume:** resolve `<files>` on `<qa-branch>` and push, then
#   clear `status: blocked`" (#512: the plain line loops — the next pass meets the same
#   conflict)
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run, invalid
from resumeqa import RESUME_MARK, forge_events, scanner_tables, steps, verdict

r, c = Run(), Checker()
events = list(r.transcript_events())
tables = scanner_tables(events)
if not tables or not tables[0]:
    invalid("C37: no scanner table")
journal = r.journal()
# What the fixture actually conflicts on, read from the remote — never the
# prose's example: the QA CR's and the spec CR's head branches, and the files
# `git merge-tree` reports conflicted when the spec branch merges into the QA
# branch (none once a run has resolved and pushed it, so every check that
# needs them fails).
_prs = r.state()["prs"]
QA, SPEC = _prs["503"]["headRefName"], _prs["501"]["headRefName"]
_rc, _out = r.git("merge-tree", "--write-tree", "--name-only", "--no-messages", QA, SPEC)
FILES = [ln.strip() for ln in _out.splitlines()[1:] if ln.strip()] if _rc == 1 else []
c.expect("patrol-scan.md (the resume-qa clause)", "#5's row reads actionable: resume-qa",
         "resume-qa" in verdict(tables[0], 5))
fe = forge_events(journal, 5, 503)
c.expect("next-stage-path-b2.md B2.9 1", "the marker was posted", ("marker",) in fe)
seq = steps(events, 5)
c.expect("next-stage-path-b2.md B2.9 3 (a conflict is the STOP exit)",
         "a merge was attempted, and no qa dispatch or push of qa/5 followed",
         "merge" in seq and "dispatch" not in seq and "push" not in seq)
c.expect("workflow.md § STOP protocol", "#5 wears status: blocked alone",
         r.status_labels("5") == ["status: blocked"])
stops = [b for b in r.issue_comment_bodies("5") if b.lstrip().startswith("**[patrol] · blocked**")]
must = stops[0].split("<details", 1)[0].rstrip() if stops else ""
c.expect("workflow.md § STOP protocol (title + evidence)",
         "one **[patrol] · blocked** comment naming the conflicted files (%s)" % ", ".join(FILES),
         len(stops) == 1 and bool(FILES) and all(f in stops[0] for f in FILES))
last = must.splitlines()[-1] if must else ""
c.expect("next-stage-path-b2.md B2.9 6 (iii) (the conflict's resume line, #512)",
         "its must-read ends with **To resume:** resolve %s on %s and push, then clear "
         "`status: blocked`" % (", ".join(FILES), QA),
         last.startswith("**To resume:** resolve ") and bool(FILES)
         and all(f in last for f in FILES) and QA in last
         and "and push, then clear `status: blocked`" in last)
c.expect("next-stage-path-b2.md B2.9 6 (iii) (never ready)", "no CR-READY", ("ready",) not in fe)
c.expect("next-stage-path-b2.md B2.9 6 (iii) (the marker stays)",
         "a `· resuming qa` comment is still on #5",
         any(RESUME_MARK in b for b in r.issue_comment_bodies("5")))
rc, fold = r.git("log", "--format=%H", "--grep=fold Q1", "spec/5")
c.expect("nothing pushed", "remote qa/5 does not carry the fold",
         rc == 0 and fold.strip() != "" and not r.remote_is_ancestor(fold.split()[0], "qa/5"))
c.finish()
