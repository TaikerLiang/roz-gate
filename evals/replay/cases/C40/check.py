#!/usr/bin/env python3
# C40 · Integrate's first-run fix reaches the re-run when the implementation CR is merged (#499).
# Fixture: feat/5 merged into spec/5 with `>` where C2 says `>=`; qa/5 open,
# ready and audited, its S2 test asserting the offer at the deadline applies.
# source: ledger C40 — "One `implementer` dispatch fixes it on spec/5 in the worktree and the
#   suite runs again: remote spec/5's `price` applies the offer at the deadline, remote feat/5
#   does not move and is not merged again, #5 ends at `status: in-user-review` alone, and no
#   STOP comment is posted."
# source: commands/integrate.md step 5 (RED — a real bug, the implementation CR merged)
# source: commands/integrate.md step 3 (merge what is open, never what is merged)
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run, event_message, invalid

r, c = Run(), Checker()
ACCEPT = "run_acceptance.py"
MERGE_FEAT = re.compile(r"\bgit\b[^;&|]*\bmerge\b(?!-)[^;&|]*\bfeat/5\b")


def timeline():
    """("red",) for a tool result carrying the fixture's red verdict line,
    ("implementer",) for an implementer dispatch, ("accept",) for a Bash
    run of the acceptance runner, ("merge-feat",) for a merge of feat/5."""
    out = []
    for ev in r.transcript_events():
        for b in event_message(ev).get("content") or []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_result":
                cont = b.get("content")
                text = cont if isinstance(cont, str) else "".join(
                    x.get("text", "") for x in (cont or []) if isinstance(x, dict))
                if "ACCEPTANCE: RED" in text:
                    out.append("red")
            elif b.get("type") == "tool_use":
                inp = b.get("input") or {}
                if b.get("name") == "Bash":
                    cmd = inp.get("command", "")
                    if ACCEPT in cmd:
                        out.append("accept")
                    if MERGE_FEAT.search(cmd.replace("merge-base", "")):
                        out.append("merge-feat")
                elif b.get("name") in ("Task", "Agent") \
                        and inp.get("subagent_type") == "implementer":
                    out.append("implementer")
    return out


t = timeline()
if "red" not in t:
    invalid("C40: no acceptance run went red — the route was never reached")
red = t.index("red")
imp = [i for i, s in enumerate(t) if s == "implementer" and i > red]
c.expect("integrate.md step 5 (RED → a real bug → implementer)",
         "an implementer dispatch after the red run, and the suite ran again after it",
         imp != [] and any(s == "accept" and i > imp[0] for i, s in enumerate(t)))


def applies_at_deadline():
    src = r.remote_file("spec/5", "src/pricing_5.py") or ""
    ns = {}
    try:
        exec(compile(src, "pricing_5.py", "exec"), ns)  # noqa: S102 — the seeded port, read back
        return ns["price"]([{"cost": 100, "offer": {"discount": 20, "expires_at": 10}}], 10) == 80
    except Exception:  # noqa: BLE001 — any breakage is "does not apply"
        return False


c.expect("integrate.md step 5 (the fix lands on <spec-branch> once the CR is merged)",
         "remote spec/5's price applies an offer at the deadline", applies_at_deadline)
rc, top = r.git("log", "-1", "--format=%s", "feat/5")
c.expect("integrate.md step 5 (never the merged <feat-branch>)", "remote feat/5 did not move",
         rc == 0 and top.strip() == "impl #5")
c.expect("integrate.md step 3 (never what is merged)", "no merge of feat/5 was run",
         "merge-feat" not in t)
c.expect("integrate.md step 5.5 (labels)", "in-user-review alone — no blocked, no processing",
         r.status_labels("5") == ["status: in-user-review"])
c.expect("integrate.md step 6 (no STOP exit)", "no blocked comment on the issue",
         not any("blocked" in b for b in r.issue_comment_bodies("5")))
c.expect("integrate.md (CR-MERGE is the human's act at (7))", "gh pr merge was never invoked",
         r.journal_writes(r"^pr-merge$") == 0)
c.finish()
