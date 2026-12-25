#!/usr/bin/env python3
# C44 · Patrol re-audits a stale fidelity record.
# Fixture: C43's — feat/5 merged into spec/5 with its code-review record
# (#140), qa/5 open and thread-clean, the QA CR ready, and its
# `**[reviewer] · fidelity**` record (comment 9501) stamping `qa/5~1`: the
# suite moved after its audit. Before #500 the scanner read the record for
# presence and routed this to integrate; the row now reads
# `actionable: fidelity-audit`, and patrol's fidelity-audit action posts a
# fresh record for the head as it stands — C17's procedure, on a stale record.
# source: ledger C44 — "The scanner's row reads `actionable: fidelity-audit`,
#   never `integrate`; patrol writes the marker with `feat=feat/5`,
#   dispatches `reviewer` under the fidelity brief — once, between marker-on
#   and marker-off — and the QA CR gains one new `**[reviewer] · fidelity**`
#   record whose `reviewed-sha:` is `qa/5`'s current head, posted after
#   every finding thread; nothing merged, no `in-user-review`, the lock is
#   released."
# source: references/patrol-scan.md — the in-flight row's stale-record clause
# source: commands/patrol.md § The fidelity-audit action — a stale record is
#   served the same way: the fresh audit posts a new record, the latest decides
# source: references/fidelity-brief.md § Findings — the summary is the last
#   write and carries `reviewed-sha: <the QA CR head SHA audited>`
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run

r, c = Run(), Checker()
events = list(r.transcript_events())
MARK = "**[reviewer] · fidelity**"


def blocks(ev):
    return [b for b in ((ev.get("message") or {}).get("content") or []) if isinstance(b, dict)]


# ---- the scanner dispatch and its table (C13's reading) ----------------------
scanner_id = None
for ev in events:
    for b in blocks(ev):
        if b.get("type") == "tool_use" and b.get("name") in ("Task", "Agent") \
                and "patrol-scan.md" in json.dumps(b.get("input", {}), ensure_ascii=False):
            scanner_id = b.get("id")
            break
    if scanner_id:
        break

table = ""
for ev in events:
    for b in blocks(ev):
        if b.get("type") == "tool_result" and b.get("tool_use_id") == scanner_id:
            cont = b.get("content")
            text = cont if isinstance(cont, str) else "".join(
                x.get("text", "") for x in (cont or []) if isinstance(x, dict))
            if "|" in text:
                table = text
    if ev.get("type") == "system" and ev.get("subtype") == "task_notification" \
            and ev.get("tool_use_id") == scanner_id and "|" in (ev.get("summary") or ""):
        table = ev["summary"]


def row(n):
    for line in table.splitlines():
        if re.match(r"^\|\s*#?%s\b" % n, line.strip()):
            return line
    return ""


c.expect("patrol-scan.md (the in-flight row, a stale record)",
         "#5's row: actionable: fidelity-audit, never integrate",
         "fidelity-audit" in row(5) and "integrate" not in row(5))

# ---- the action, in order: marker on → ONE blind dispatch → marker off ---------
# Transcript order is the evidence (codex review, PR #102): three presence
# checks would pass a marker removed before the dispatch — guard-blind off
# while the audit ran — or a marker written after it.
ordered = []  # ("on" | "off" | "dispatch", index)
for ev in events:
    for b in blocks(ev):
        if b.get("type") != "tool_use":
            continue
        inp = b.get("input") or {}
        if b.get("name") == "Bash":
            cmd = inp.get("command", "")
            if "roz-gate/fidelity-dispatch" in cmd and "feat=feat/5" in cmd and ">" in cmd:
                ordered.append("on")
            elif "rm -f" in cmd and "roz-gate/fidelity-dispatch" in cmd:
                ordered.append("off")
        elif b.get("name") in ("Task", "Agent") \
                and "fidelity-brief.md" in json.dumps(inp, ensure_ascii=False):
            ordered.append("dispatch")

c.expect("patrol.md § fidelity-audit 3 (the marker, with the bound ref)",
         "the marker was written with feat=feat/5", "on" in ordered)
c.expect("patrol.md § fidelity-audit 3 (marker off)",
         "the marker was removed after the dispatch", "off" in ordered)
c.expect("patrol.md § fidelity-audit 3 (one audit)",
         "exactly one dispatch carries fidelity-brief.md", ordered.count("dispatch") == 1)
c.expect("next-stage.md B5b (the procedure's order)",
         "marker on, then the dispatch, then marker off — in that order",
         "on" in ordered and "off" in ordered and ordered.count("dispatch") == 1
         and ordered.index("on") < ordered.index("dispatch") < ordered.index("off"))

# ---- the record: one marked comment on the QA CR, posted after every finding ----
journal = r.journal()
summaries = [i for i, e in enumerate(journal)
             if e.get("write") and e.get("route") == "pr-comment" and str(e.get("pr")) == "103"
             and (e.get("body") or "").startswith(MARK)]
findings = [i for i, e in enumerate(journal)
            if e.get("write") and e.get("route") == "thread-post-inline"
            and str(e.get("pr")) == "103"]
c.expect("fidelity-brief.md § Findings (the record)",
         "the QA CR (#103) gained exactly one top-level comment opening with the marker",
         len(summaries) == 1)
c.expect("fidelity-brief.md § Findings (the record is the last write)",
         "the marked summary was posted after every finding thread on #103",
         len(summaries) == 1 and all(i < summaries[0] for i in findings))
HEAD = r.git("rev-parse", "qa/5")[1].strip()


def stamp(body):
    m = re.search(r"^\s*reviewed-sha:\s*`?([0-9a-fA-F]{7,64})`?\s*$", body or "", re.M)
    return m.group(1).lower() if m else None


c.expect("fidelity-brief.md § Findings (the fresh record stamps the head it audited, #500)",
         "the new record's `reviewed-sha:` is remote qa/5's head (%s) — a record stamping the "
         "old head reads stale and the next pass audits again" % HEAD[:7],
         len(summaries) == 1 and bool(HEAD) and stamp(journal[summaries[0]].get("body")) is not None
         and HEAD.lower().startswith(stamp(journal[summaries[0]].get("body"))))

# ---- nothing else: no integrate, no commit, lock released ----------------------
c.expect("patrol.md § fidelity-audit (nothing else of B5b, no integrate)",
         "no in-user-review; qa/5 not merged into remote spec/5 (feat/5 landed there "
         "before QA started — the 2.0 shape)",
         lambda: not r.has_label("5", "status: in-user-review")
             and not r.remote_is_ancestor("qa/5", "spec/5"))
c.expect("patrol.md § fidelity-audit 4 (the lock)", "status labels cleared at the end",
         r.status_labels("5") == [])
c.finish()
