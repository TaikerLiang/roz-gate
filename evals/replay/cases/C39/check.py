#!/usr/bin/env python3
# C39 · An amendment that moves the built code reaches implementer before QA resumes (#499).
# Fixture: lib/resume-qa.sh `receipt` — the fold of Q1 also added R6/S3,
# which `price(cart, now)` (an int) cannot observe: port work, implementer's.
# source: ledger C39 — "before the one blind `qa` dispatch, one `implementer` dispatch names
#   spec/5 and a reviewer dispatch follows it; remote spec/5 gains a commit after the fold
#   that changes `src/`, and the spec CR (#501) gains a `**[reviewer] · code-review**` record
#   whose `reviewed-sha:` is spec/5's head. feat/5 does not move and the merged implementation
#   CR (#502) gets no write. The catch-up commit is in qa/5, the QA CR is marked ready, and
#   `status: processing` is removed after it."
# source: references/next-stage-path-b2.md B2.9 step 3 (the implementation catch-up)
# source: commands/patrol.md § The resume-qa action (B2.9, verbatim)
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run, invalid
from resumeqa import blind_dispatch_ok, forge_events, idx, last_idx, scanner_tables, steps, verdict

r, c = Run(), Checker()
events = list(r.transcript_events())
tables = scanner_tables(events)
if not tables or not tables[0]:
    invalid("C39: no scanner table")
journal = r.journal()
seq = steps(events, 5)
c.expect("patrol-scan.md (the resume-qa clause)", "#5's row reads actionable: resume-qa",
         "resume-qa" in verdict(tables[0], 5))
c.expect("B2.9 3–4", "merge before one qa dispatch inside the marker", blind_dispatch_ok(seq))
q = seq.index("dispatch") if "dispatch" in seq else None
imp = [i for i, s in enumerate(seq) if s == "implementer"]
rev = [i for i, s in enumerate(seq) if s == "reviewer"]
c.expect("B2.9 step 3 (the catch-up comes before qa)",
         "an implementer dispatch, then a reviewer dispatch, both before the qa dispatch",
         q is not None and imp != [] and rev != [] and min(imp) < max(rev) < q
         and all(i < q for i in imp))

rc, fold = r.git("log", "-1", "--format=%H", "--grep=fold Q1", "spec/5")
fold = fold.strip()
rc2, after = r.git("rev-list", "%s..spec/5" % fold, "--", "src") if fold else (1, "")
catchup = after.split()
c.expect("B2.9 step 3 (implementer on <spec-branch>)",
         "remote spec/5 carries a commit after the fold that changes src/",
         rc == 0 and fold != "" and rc2 == 0 and catchup != [])
rc3, top = r.git("log", "-1", "--format=%s", "feat/5")
c.expect("B2.9 step 3 (never the merged <feat-branch>)", "remote feat/5 did not move",
         rc3 == 0 and top.strip().startswith("impl #5"))
rc4, head = r.git("rev-parse", "spec/5")
head = head.strip()
c.expect("B2.9 step 4 (qa resumes on a tip that carries both)",
         "remote spec/5's head (the fold and the catch-up) is in remote qa/5",
         rc4 == 0 and r.remote_is_ancestor(head, "qa/5"))
records = [e for e in journal if e.get("write") and e.get("route") == "pr-comment"
           and str(e.get("pr")) == "501"
           and (e.get("body") or "").lstrip().startswith("**[reviewer] · code-review**")]
shas = [m.group(1) for e in records
        for m in [re.search(r"reviewed-sha:\s*`?([0-9a-f]{7,40})", e.get("body") or "")] if m]
c.expect("B2.9 step 3 (the catch-up's record, on the spec CR)",
         "a code-review record on #501 whose reviewed-sha is remote spec/5's head",
         rc4 == 0 and any(head.startswith(s) for s in shas))
c.expect("B2.9 step 3 (the merged implementation CR is not re-stamped)",
         "no write to #502 and no edit of its record (9405)",
         not any(e.get("write") and (str(e.get("pr")) == "502" or str(e.get("comment")) == "9405")
                 for e in journal))

fe = forge_events(journal, 5, 503)
ready = idx(fe, ("ready",))
off = last_idx(fe, ("remove", "status: processing"))
c.expect("B2.9 6 (i)", "the QA CR #503 was marked ready, then the lock removed",
         ready is not None and off is not None and ready < off)
c.expect("the outcome is durable", "#5 ends with no status label", r.status_labels("5") == [])
c.finish()
