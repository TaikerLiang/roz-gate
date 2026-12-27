#!/usr/bin/env python3
# C36 · A resumed QA's new question returns the issue to spec review (#495).
# Fixture: lib/resume-qa.sh `finding` — the fold of Q1 says an offer at the
# deadline "has expired"; `## Glossary` says expired is strictly before now.
# source: ledger C36 — "patrol merges `origin/spec/5` into qa/5 before one blind `qa`
#   dispatch, and the outcome is B2.5's: spec/5 gains a `[qa] · Q2` item in `## Open
#   Questions`, the spec CR gains one `**[qa] · Q2` thread, `status: in-spec-review` is added
#   and `status: processing` removed after it; the QA CR stays a draft (no CR-READY). The fold
#   commit is in qa/5."
# source: references/next-stage-path-b2.md B2.9 6 (ii) and B2.5 — "each item verbatim"
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run, invalid
from resumeqa import blind_dispatch_ok, forge_events, idx, last_idx, scanner_tables, steps, verdict

r, c = Run(), Checker()
events = list(r.transcript_events())
tables = scanner_tables(events)
if not tables or not tables[0]:
    invalid("C36: no scanner table")
journal = r.journal()
c.expect("patrol-scan.md (the resume-qa clause)", "#5's row reads actionable: resume-qa",
         "resume-qa" in verdict(tables[0], 5))
c.expect("next-stage-path-b2.md B2.9 3–4", "merge before one qa dispatch inside the marker",
         blind_dispatch_ok(steps(events, 5)))
spec = r.remote_file("spec/5", "docs/specs/5/spec.md") or ""
c.expect("next-stage-path-b2.md B2.5 (append)", "remote spec/5's Open Questions carry a Q2 item",
         "· Q2" in spec.split("## Open Questions", 1)[-1])


def q2(body):
    """The thread opens with the item's marker; the Open Questions bullet
    (`- `) may stay on it — B2.5 posts each item verbatim (#512)."""
    b = (body or "").lstrip()
    return (b[2:].lstrip() if b.startswith("- ") else b).startswith("**[qa] · Q2")


# a thread's body is its comment's last: an edit of the same comment (a body
# posted as `@file` and PATCHed, C36/4 on daec839) is what the forge shows
edited = {str(e.get("comment")): e.get("body") for e in journal
          if e.get("write") and e.get("route") == "review-comment-edit"
          and str(e.get("pr")) == "501"}
threads = [e for e in journal if e.get("write") and e.get("route") == "thread-post-inline"
           and str(e.get("pr")) == "501"
           and q2(edited.get(str(e.get("comment")), e.get("body"))
                  if e.get("comment") is not None else e.get("body"))]
c.expect("next-stage-path-b2.md B2.5 (the thread)",
         "the spec CR (#501) gained one [qa] · Q2 thread",
         len(threads) == 1)
fe = forge_events(journal, 5, 503)
back = idx(fe, ("add", "status: in-spec-review"))
off = last_idx(fe, ("remove", "status: processing"))
c.expect("next-stage-path-b2.md B2.9 6 (ii)", "status: in-spec-review added, then the lock removed",
         back is not None and off is not None and back < off)
c.expect("next-stage-path-b2.md B2.9 6 (ii) (never a partial suite promoted)",
         "no CR-READY; the QA CR is still a draft",
         ("ready",) not in fe and r.state()["prs"]["503"].get("isDraft") is True)
c.expect("the outcome is durable", "#5 ends wearing status: in-spec-review alone",
         r.status_labels("5") == ["status: in-spec-review"])
rc, fold = r.git("log", "--format=%H", "--grep=fold Q1", "spec/5")
c.expect("next-stage-path-b2.md B2.9 3 (the fold reached QA)", "the fold commit is in remote qa/5",
         rc == 0 and fold.strip() != "" and r.remote_is_ancestor(fold.split()[0], "qa/5"))
c.finish()
