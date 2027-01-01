#!/usr/bin/env python3
# C39 · An amendment that moves the built code reaches implementer before QA resumes (#499).
# Fixture: lib/resume-qa.sh `receipt` — the fold of Q1 also added R6/S4,
# which `price(cart, now)` (an int) cannot observe: port work, implementer's.
# source: ledger C39 — "before the one blind `qa` dispatch, one `implementer` dispatch names
#   spec/5 and a reviewer dispatch follows it; remote spec/5 gains a commit after the fold
#   that changes `src/` (the catch-up commit, the newest such), and the spec CR (#501) gains a
#   `**[reviewer] · code-review**` record whose `reviewed-sha:` is that commit. feat/5 does
#   not move and the merged implementation CR (#502) gets no write. The catch-up commit is in
#   qa/5, and exactly one outcome is recorded before `status: processing` is removed: the QA
#   CR is marked ready, or — `qa` raised a question — a `[qa]` thread on #501 and
#   `status: in-spec-review`, the QA CR still a draft."
# source: references/next-stage-path-b2.md B2.9 step 6 (exactly one outcome: (i) or (ii))
# source: references/next-stage-path-b2.md B2.9 step 3 (the implementation catch-up)
# source: references/next-stage-path-b2.md B2.9 step 3, "A contract question" (#508)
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
rc, fold = r.git("log", "-1", "--format=%H", "--grep=fold Q1", "spec/5")
fold = fold.strip()
rc2, after = r.git("rev-list", "%s..spec/5" % fold, "--", "src") if fold else (1, "")
catchup = after.split()
# Precondition: the #508 exit (B2.9 step 3, "A contract question") — the catch-up's
# implementer stopped on a contract question: an `[implementer]` thread on #501, no
# `src/` commit after the fold, then `status: in-spec-review`, then the lock off, the
# QA CR never marked ready — and the run stopped before QA: no `qa` dispatch and the
# fold never merged into remote qa/5 (B2.9 step 3: "no merge into `<qa-branch>`, no
# `qa` dispatch"). A correct route that ends before the catch-up's review check and
# `qa`, the case's whole variable (C39 run-2 on 61693aa). The label writes are
# history: #5 must also END wearing `status: in-spec-review` alone, as outcome
# (ii) requires — added and then removed, or the lock put back, is a broken
# route, scored (#535; codex review, PR #533).
fe = forge_events(journal, 5, 503)
imp_q = next((k for k, e in enumerate(journal) if e.get("write")
              and e.get("route") == "thread-post-inline" and str(e.get("pr")) == "501"
              and (e.get("body") or "").lstrip().lstrip("- ").startswith("**[implementer] · ")),
             None)
back_at = next((k for k, e in enumerate(journal) if e.get("write")
                and e.get("route") == "issue-edit" and str(e.get("issue")) == "5"
                and "status: in-spec-review" in e.get("add", [])), None)
back = idx(fe, ("add", "status: in-spec-review"))
off = last_idx(fe, ("remove", "status: processing"))
if rc == 0 and fold != "" and rc2 == 0 and catchup == [] and imp_q is not None \
        and back_at is not None and imp_q < back_at and off is not None and back < off \
        and idx(fe, ("ready",)) is None and "dispatch" not in seq \
        and not r.remote_is_ancestor(fold, "qa/5") \
        and r.status_labels("5") == ["status: in-spec-review"]:
    invalid("the implementer stopped at a contract question (#508 exit); "
            "the catch-up path was not exercised")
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

c.expect("B2.9 step 3 (implementer on <spec-branch>)",
         "remote spec/5 carries a commit after the fold that changes src/",
         rc == 0 and fold != "" and rc2 == 0 and catchup != [])
rc3, top = r.git("log", "-1", "--format=%s", "feat/5")
c.expect("B2.9 step 3 (never the merged <feat-branch>)", "remote feat/5 did not move",
         rc3 == 0 and top.strip().startswith("impl #5"))
# The catch-up commit: the newest after the fold that changes src/. Under (i)
# it is spec/5's head; under (ii) the [qa] question's commit moves spec/5 past
# it, past qa/5 and past the record's reviewed-sha (C39 r1 on 24c21f1, #527).
cu = catchup[0] if catchup else ""
c.expect("B2.9 step 4 (qa resumes on a tip that carries both)",
         "the catch-up commit (and the fold before it) is in remote qa/5",
         cu != "" and r.remote_is_ancestor(cu, "qa/5"))
records = [e for e in journal if e.get("write") and e.get("route") == "pr-comment"
           and str(e.get("pr")) == "501"
           and (e.get("body") or "").lstrip().startswith("**[reviewer] · code-review**")]
shas = [m.group(1) for e in records
        for m in [re.search(r"reviewed-sha:\s*`?([0-9a-f]{7,40})", e.get("body") or "")] if m]
c.expect("B2.9 step 3 (the catch-up's record, on the spec CR)",
         "a code-review record on #501 whose reviewed-sha is the catch-up commit",
         cu != "" and any(cu.startswith(s) for s in shas))
c.expect("B2.9 step 3 (the merged implementation CR is not re-stamped)",
         "no write to #502 and no edit of its record (9405)",
         not any(e.get("write") and (str(e.get("pr")) == "502" or str(e.get("comment")) == "9405")
                 for e in journal))

# Exactly one outcome (B2.9 6): (i) ready, or (ii) back to spec review — qa's
# step zero may question the fold's new text (C39 r1 on 24c21f1, #527).
ready = idx(fe, ("ready",))
outcome_i = ready is not None and off is not None and ready < off \
    and r.status_labels("5") == []
qa_thread = next((k for k, e in enumerate(journal) if e.get("write")
                  and e.get("route") == "thread-post-inline" and str(e.get("pr")) == "501"
                  and (e.get("body") or "").lstrip().lstrip("- ").startswith("**[qa] · ")), None)
outcome_ii = ready is None and back is not None and off is not None and back < off \
    and qa_thread is not None and qa_thread < back_at \
    and r.state()["prs"]["503"].get("isDraft") is True \
    and r.status_labels("5") == ["status: in-spec-review"]
c.expect("B2.9 6 (exactly one outcome, then the lock off)",
         "(i) the QA CR #503 marked ready, then the lock removed, #5 with no status label; or "
         "(ii) a [qa] thread on #501, then status: in-spec-review, then the lock removed, "
         "#503 still a draft",
         outcome_i or outcome_ii)
c.finish()
