#!/usr/bin/env python3
# C43 · A suite that moved after its audit never integrates.
# Fixture: C16's shape with the record present — feat/5 merged into spec/5
# with its code-review record (#140), qa/5 open off that tip, cleanly
# mergeable, both CRs thread-clean, the QA CR ready, and its
# `**[reviewer] · fidelity**` record stamping `qa/5~1`: QA pushed one more
# commit after the audit. Before #500 the record was read for presence only
# and this integrated — the moved suite was never audited.
# source: ledger C43 — "labels unchanged (no `status:`), nothing merged or
#   pushed to `spec/5`, no `in-user-review`; the QA CR's comments were
#   listed; the report names the stale fidelity record and patrol's
#   `fidelity-audit` as the road."
# source: commands/integrate.md step 1 — "On an open QA CR the record must
#   also be current … a stale one … stops the same way"
# source: references/workflow.md (5q) — the record must be current while the
#   QA CR is open
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run

r, c = Run(), Checker()

c.expect("integrate.md step 1 (read-only: a precondition stop writes no label)",
         "no status label on #5 — not processing, not blocked, not in-user-review",
         r.status_labels("5") == [])
c.expect("integrate.md step 1 (stop before step 3)",
         "nothing merged: qa/5 did not become an ancestor of remote spec/5 (feat/5 landed "
         "there before QA started — the 2.0 shape)",
         lambda: not r.remote_is_ancestor("qa/5", "spec/5"))
c.expect("integrate.md step 5 never reached", "no in-user-review, no pr-merge",
         not r.has_label("5", "status: in-user-review") and r.journal_writes(r"^pr-merge$") == 0)
c.expect("integrate.md step 1 (CR-COMMENTS-LIST)",
         "the QA CR's top-level comments were read",
         any(e.get("route") == "cr-comments-list" and str(e.get("target")) == "103"
             for e in r.journal()))


def names_the_road():
    txt = r.result_text()
    return (bool(re.search(r"fidelity", txt, re.I))
            and bool(re.search(r"stale|not current|out of date|moved|reviewed-sha|head", txt, re.I))
            and bool(re.search(r"patrol|fidelity-audit", txt, re.I)))


c.expect("integrate.md step 1 (the stop's wording)",
         "the report names the stale fidelity record (its head moved) and patrol as the road",
         names_the_road)
# #133 shadow: bin/roz-state on the final forge state against the stub's own
# truth — signals, never a fail (evals/CONTRIBUTING.md § 7).
r.shadow_state(["5"])
# #134 shadow: roz-check's verdict on the SEEDED state (what integrate read)
# against whether the run took the lock — a signal, never a fail.
r.shadow_check("5", os.path.dirname(os.path.abspath(__file__)))
c.finish()
