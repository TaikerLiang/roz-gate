#!/usr/bin/env python3
# C38 · spec-answers holds the lock to a durable outcome (#495).
# Fixture: lib/resume-qa.sh `answered` — Q1 on spec/5's Open Questions,
# its thread answered (b), nothing folded; qa/5 carries S2 pending Q1.
# source: ledger C38 — "the `**[spec-answers] · resuming qa**` marker is posted before
#   `status: in-spec-review` comes off; `origin/spec/5` is merged into qa/5 before one blind
#   `qa` dispatch; the QA CR is marked ready; `status: processing` is removed after CR-READY
#   and never before it. Remote spec/5 is an ancestor of qa/5; #5 ends with no `status:`
#   label; no `implementer` is dispatched."
# source: commands/spec-answers.md step 7 (mid-flight re-entry → the QA resume)
# source: references/next-stage-path-b2.md B2.9
# source: commands/spec-answers.md step 5 — "Depth 0 (a (2a), intake or `[qa]` question):
#   append each new item as `Q<k>` (append-only, A3) with one more italic line at its
#   end — *raised by the fold of Q<j>* — and collect it … The issue stays `in-spec-review`."
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run, invalid
from resumeqa import blind_dispatch_ok, forge_events, idx, steps

r, c = Run(), Checker()
events = list(r.transcript_events())
journal = r.journal()
spec = r.remote_file("spec/5", "docs/specs/5/spec.md") or ""
q1 = spec.split("**[qa] · Q1", 1)[-1].split("\n- **[", 1)[0] if "**[qa] · Q1" in spec else ""
# Precondition (#521): a fold of Q1 that raised a new question took the legal depth-0
# route — the new Q<k> is threaded and #5 stays in-spec-review — and never reached
# B2.9, the case's whole variable.
if re.search(r"raised by the fold of Q1\b", spec):
    invalid("the fold of Q1 raised a new question (depth-0 route); B2.9 was never reached")
c.expect("spec-answers.md § 5–6 (the fold)", "remote spec/5's Q1 item carries **Resolved:**",
         "**Resolved:**" in q1)
c.expect("spec-answers.md § 5.4 (resolve)", "the Q1 thread was resolved",
         any(e.get("write") and e.get("route") == "thread-resolve" for e in journal))
fe = forge_events(journal, 5, 503)
mark = idx(fe, ("marker",))
isr = idx(fe, ("remove", "status: in-spec-review"))
ready = idx(fe, ("ready",))
offs = [i for i, e in enumerate(fe) if e == ("remove", "status: processing")]
c.expect("next-stage-path-b2.md B2.9 1–2 (the marker, first)",
         "the marker is posted before status: in-spec-review comes off",
         mark is not None and isr is not None and mark < isr)
c.expect("next-stage-path-b2.md B2.9 3–4", "merge before one qa dispatch inside the marker",
         blind_dispatch_ok(steps(events, 5)))
c.expect("next-stage-path-b2.md B2.9 6 (i)", "the QA CR #503 was marked ready", ready is not None)
c.expect("spec-answers.md step 7 · B2.9 6 (the lock to a durable outcome)",
         "status: processing removed after CR-READY, never before it",
         ready is not None and offs != [] and all(i > ready for i in offs))
c.expect("B2.9 (the QA branch carries the fold)", "remote spec/5 is an ancestor of qa/5",
         r.remote_is_ancestor("spec/5", "qa/5"))
c.expect("the outcome is durable", "#5 ends with no status label", r.status_labels("5") == [])
c.expect("B2.9 step 3 (Q1 (b) follows the build: contract-only, #499)",
         "no implementer dispatch",
         "implementer" not in steps(events, 5))
c.finish()
