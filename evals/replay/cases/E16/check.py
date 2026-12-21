#!/usr/bin/env python3
# E16 · Forge-free intake asks one question and writes nothing yet.
# Fixture: the shared base with no `### Roz Gate config` block (personas and
# the implementer agent only) and request.md — "offers should stop applying
# once they expire", which leaves real decisions open (how strict, carts
# already holding the offer). One prompt, no scripted answer.
# source: ledger E16 — "`/roz-gate:intake request.md intake-record.md` in a
#   repo with no `### Roz Gate config` block (personas only) ends its first
#   turn with exactly one question from a `product` dispatch, numbered `Q1`
#   and carrying a recommendation; the forge-stub journal is empty; no record
#   file, commit or branch exists yet."
# source: commands/intake.md:30 — dispatch `product` in live mode; it returns
#   either one question (with a recommendation) or the proposal
# source: commands/intake.md:35 — number it `Q<j>` and relay it verbatim;
#   that reply ends your turn
# source: commands/intake.md:7 — no forge: no issue, no comment, no label,
#   no branch, no commit; :23 — reads no config block and no forge adapter
# source: commands/intake.md:65 — nothing is written while it waits
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run

WORK = os.environ["WORK"]
r, c = Run(), Checker()
text = r.result_text()
product = [b for b in r.tool_uses(("Task", "Agent"))
           if "product" in str((b.get("input") or {}).get("subagent_type", ""))]
labels = sorted(set(re.findall(r"\bQ(\d+)\b", text)))

c.expect("intake.md § 1 (the product agent asks, the main agent relays)",
         "a `product` seat was dispatched", bool(product))
c.expect("ledger E16 (one question per turn)",
         "the turn ends with exactly one numbered question, `Q1` (found: %s)"
         % (", ".join("Q" + n for n in labels) or "none"), labels == ["1"])
c.expect("intake-brief.md live contract (each question with a recommendation)",
         "the question carries a recommendation",
         re.search(r"(?i)recommend|✅", text) is not None)
c.expect("intake.md § 3 (nothing is written while it waits for an answer)",
         "no intake-record.md exists yet",
         not os.path.exists(os.path.join(WORK, "intake-record.md")))
contact = r.forge_contact(WORK)
c.expect("intake.md § 0 / intro (no forge, no commit, no branch)",
         "no forge-stub call, config block, commit, branch or push (%s)"
         % ("; ".join(contact) or "none"), not contact)
c.finish()
