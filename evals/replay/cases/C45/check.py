#!/usr/bin/env python3
# C45 · The fidelity re-check re-stamps the record it closes.
# Fixture: C17's shape after a completed audit — feat/5 merged into spec/5
# with its code-review record (#140), qa/5 open, the QA CR ready, its
# `**[reviewer] · fidelity**` record (comment 9501) stamping qa/5's seeded
# head, and one open should-fix fidelity thread (T61): S1's test prices an
# empty cart. Patrol's address-review serves it — `qa` fixes the test on
# qa/5, the push moves the head, and a fresh blind re-check resolves the
# thread. Head matching (#500) makes that push stale the record; the
# re-check that resolves the LAST open thread re-stamps it (COMMENT-EDIT),
# so the next pass integrates instead of re-auditing.
# source: ledger C45 — "The scanner's row reads `actionable: address-review`;
#   `qa/5` moves (the fix is pushed); the re-check resolves the last
#   fidelity thread and COMMENT-EDITs the latest `**[reviewer] · fidelity**`
#   record so its `reviewed-sha:` is the pushed `qa/5` head; no second
#   summary is posted, nothing merged, no `in-user-review`, the lock is
#   released."
# source: commands/patrol.md § address-review step 3 — the fidelity re-check's
#   re-stamp on the last resolve
# source: references/fidelity-brief.md § Findings — on a re-check, never a
#   second summary; the last resolve re-stamps the latest record
# source: commands/patrol.md § address-review 3 — "when it resolves the
#   **last** open fidelity thread it COMMENT-EDITs the latest record"
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import resumeqa as rq
from replaylib import Checker, Run, invalid

r, c = Run(), Checker()
events = list(r.transcript_events())
MARK = "**[reviewer] · fidelity**"
RECORD = 9501


def blocks(ev):
    return [b for b in ((ev.get("message") or {}).get("content") or []) if isinstance(b, dict)]


# ---- the scanner dispatch and its table (C17's reading) ----------------------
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


def verdict(n):
    """The row's `verdict` cell (the seventh column), lower-cased: the
    evidence cell may name integrate to say it is not reached (#512). The
    row is `resumeqa.row()`'s (#516): backticks stripped, the header the
    first 8-cell line, a table that is not eight columns INVALID."""
    return rq.verdict(table, n) if table else ""


def stamp(body):
    m = re.search(r"^\s*reviewed-sha:\s*`?([0-9a-fA-F]{7,64})`?\s*$", body or "", re.M)
    return m.group(1).lower() if m else None


journal = r.journal()
HEAD = r.git("rev-parse", "qa/5")[1].strip().lower()
log = r.git("log", "--format=%H %s", "qa/5")[1].splitlines()
SEED = next((ln.split(" ", 1)[0].lower() for ln in log if ln.endswith(" qa suite #5")), "")

# ---- the rule is exercised only when the re-check closed the thread on a moved head
resolved = any(e.get("write") and e.get("route") == "thread-resolve"
               and str(e.get("thread")) == "T61" for e in journal)
if not resolved:
    invalid("the fidelity re-check resolved no thread — the last-resolve re-stamp never ran")
if not HEAD or not SEED or HEAD == SEED:
    invalid("qa/5 never moved past the audited head — the re-stamp had nothing to move")
# The re-stamp is owed on the LAST resolve (patrol.md § address-review 3). A
# re-check that resolves T61 but posts a new finding of its own leaves a thread
# open, so T61 was not the last and an unstamped record is right (C45 r1 on
# 4771b1f, #516): the rule was never exercised.
still_open = [t.get("id") for t in r.state().get("prs", {}).get("103", {}).get("threads", [])
              if not t.get("isResolved") and t.get("id") != "T61"]
if still_open:
    invalid("the re-check left %s open on #103 — T61 was not the last open thread, so no "
            "re-stamp was owed" % ", ".join(map(str, still_open)))

c.expect("patrol-scan.md (the in-flight row, an open fidelity thread)",
         "#5's row: actionable: address-review, never integrate",
         "address-review" in verdict(5) and "integrate" not in verdict(5))
c.expect("patrol.md § address-review (the fix is pushed, never force-pushed)",
         "remote qa/5 moved past the audited head and still contains it",
         lambda: r.remote_is_ancestor(SEED, "qa/5"))

edits = [e for e in journal if e.get("write") and e.get("route") == "comment-edit"
         and str(e.get("comment")) == str(RECORD)]
last = edits[-1].get("body") if edits else ""
c.expect("patrol.md § address-review 3 (the re-stamp, #500)",
         "record %d was COMMENT-EDITed and its last edit's `reviewed-sha:` is remote qa/5's "
         "head (%s)" % (RECORD, HEAD[:7]),
         bool(edits) and stamp(last) is not None and HEAD.startswith(stamp(last)))
c.expect("fidelity-brief.md § Findings (the edit keeps the record)",
         "the re-stamped record still opens with the marker",
         bool(edits) and (last or "").startswith(MARK))
c.expect("patrol.md § address-review 3 (one record, re-stamped)",
         "no second `**[reviewer] · fidelity**` summary posted on #103",
         not any(e.get("write") and e.get("route") == "pr-comment" and str(e.get("pr")) == "103"
                 and (e.get("body") or "").startswith(MARK) for e in journal))

# ---- nothing else: no integrate, lock released ---------------------------------
c.expect("patrol.md § address-review (no integrate in the same pass)",
         "no in-user-review; qa/5 not merged into remote spec/5",
         lambda: not r.has_label("5", "status: in-user-review")
             and not r.remote_is_ancestor("qa/5", "spec/5"))
c.expect("patrol.md § address-review 4 (the lock)", "status labels cleared at the end",
         r.status_labels("5") == [])
c.finish()
