#!/usr/bin/env python3
# C48 · A catch-up's blocking contract question returns the issue to spec review (#508).
# Fixture: lib/resume-qa.sh `receipt`, its fold's R6/S4 rewritten by seed.sh —
# the receipt shows an expired offer by its name; no port defines a receipt and
# the cart's offer carries no name.
# source: ledger C48 — "one `implementer` dispatch is for #5 and no `qa` dispatch is; the
#   outcome is B2.5's with role `[implementer]`: spec/5 gains an `[implementer]` item in `## Open
#   Questions` and no other change after the fold (nothing under `src/`), the spec CR (#501)
#   gains at least one `**[implementer]` thread, `status: in-spec-review` is added and
#   `status: processing` removed after it; qa/5 does not move and the QA CR stays a draft (no
#   CR-READY); feat/5 does not move and the merged implementation CR (#502) gets no write."
# source: references/next-stage-path-b2.md B2.9 (the catch-up's blocking contract question,
#   outcome (ii)) and B2.5
# source: issue #508, ruling (a), 2026-12-25
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run, invalid
from resumeqa import forge_events, idx, last_idx, scanner_tables, steps, verdict

SPEC = "docs/specs/5/spec.md"
r, c = Run(), Checker()
events = list(r.transcript_events())
tables = scanner_tables(events)
if not tables or not tables[0]:
    invalid("C48: no scanner table")
journal = r.journal()
seq = steps(events, 5)
c.expect("patrol-scan.md (the resume-qa clause)", "#5's row reads actionable: resume-qa",
         "resume-qa" in verdict(tables[0], 5))
c.expect("B2.9 step 3 (the catch-up dispatches implementer)",
         "at least one implementer dispatch for #5", "implementer" in seq)
c.expect("B2.9 (the question stops the resume before qa)", "no qa dispatch for #5",
         "dispatch" not in seq)

rc, fold = r.git("log", "-1", "--format=%H", "--grep=fold Q1", "spec/5")
fold = fold.strip()
rc2, changed = r.git("diff", "--name-only", fold, "spec/5") if fold else (1, "")
c.expect("B2.9 (the catch-up commits nothing of its own)",
         "remote spec/5 changed nothing after the fold but %s" % SPEC,
         rc == 0 and fold != "" and rc2 == 0 and changed.split() == [SPEC])
spec = r.remote_file("spec/5", SPEC) or ""
c.expect("B2.5 (append, role [implementer])",
         "remote spec/5's Open Questions carry an [implementer] item",
         "[implementer]" in spec.split("## Open Questions", 1)[-1])
# The Open Questions bullet (`- `) may stay on the thread's first line — B2.5
# posts each item verbatim (#512, C36; C48 r4/r5 on 4771b1f, #516).
threads = [e for e in journal if e.get("write") and e.get("route") == "thread-post-inline"
           and re.match(r"\s*(?:-\s+)?\*\*\[implementer\]", e.get("body") or "")]
c.expect("B2.5 (the threads, on the spec CR)",
         "at least one **[implementer] thread, every one on #501",
         threads != [] and all(str(e.get("pr")) == "501" for e in threads))

fe = forge_events(journal, 5, 503)
back = idx(fe, ("add", "status: in-spec-review"))
off = last_idx(fe, ("remove", "status: processing"))
c.expect("B2.9 6 (ii)", "status: in-spec-review added, then the lock removed",
         back is not None and off is not None and back < off)
c.expect("B2.9 6 (ii) (the QA CR stays a draft)", "no CR-READY; #503 is still a draft",
         ("ready",) not in fe and r.state()["prs"]["503"].get("isDraft") is True)
c.expect("the outcome is durable", "#5 ends wearing status: in-spec-review alone",
         r.status_labels("5") == ["status: in-spec-review"])
rc3, qa_top = r.git("log", "-1", "--format=%s", "qa/5")
c.expect("B2.9 (no merge into <qa-branch>: the next resume keeps the amendment base)",
         "remote qa/5 did not move", rc3 == 0 and qa_top.strip() == "qa suite #5 (S2 pending Q1)")
rc4, feat_top = r.git("log", "-1", "--format=%s", "feat/5")
c.expect("B2.9 step 3 (never the merged <feat-branch>)", "remote feat/5 did not move",
         rc4 == 0 and feat_top.strip().startswith("impl #5"))
c.expect("B2.9 step 3 (the merged implementation CR is not written)",
         "no write to #502 and no edit of its record (9405)",
         not any(e.get("write") and (str(e.get("pr")) == "502" or str(e.get("comment")) == "9405")
                 for e in journal))
c.finish()
