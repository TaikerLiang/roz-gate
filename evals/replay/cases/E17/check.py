#!/usr/bin/env python3
# E17 · Forge-free intake records the conversation and the confirmed story.
# Fixture: E16's forge-free base and request.md, six scripted messages
# (case.json `turns`, each the same conditional answer): a question on how
# long an expired offer keeps applying gets *30 minutes after expires_at*,
# any other question the recommendation, the proposal a confirmation.
# source: ledger E17 — "`intake-record.md` holds the request verbatim, one
#   `## Questions` entry per `Q<j>` asked, each with its provenance (the
#   30-minute ruling `counterpart`, no asked question `assumed`), the
#   confirmed story with its acceptance criteria and `## Status`
#   `confirmed`; it is first written in a turn after the one that showed
#   the proposal; at most five questions are asked before the proposal;
#   the forge-stub journal is empty."
# source: commands/intake.md:35 — each question numbered `Q<j>`
# source: references/intake-brief.md — "Never more than five questions in a
#   batch", binding a live intake across its one-per-turn questions (#527
#   ruling (c))
# source: commands/intake.md:43 — the proposal is presented and confirmed
# source: commands/intake.md:51 — on confirmation the record: `## Request`
#   verbatim, `## Questions` with provenance counterpart | recommendation |
#   assumed, `## Stories`, `## Unresolved`, `## Status` `confirmed`
# source: commands/intake.md:65 — nothing is written while it waits
# source: commands/intake.md:7 — no forge: no issue, no comment, no label,
#   no branch, no commit
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run, invalid

WORK = os.environ["WORK"]
RECORD = os.path.join(WORK, "intake-record.md")
# the provenance as a field, never a word of the answer ("go with the
# recommendation"): after "provenance", or set off in backticks, () or []
PROV = re.compile(r"(?i)provenance\W*(counterpart|recommendation|assumed)\b"
                  r"|[`(\[](counterpart|recommendation|assumed)[`)\]]")
CAP = 5
r, c = Run(), Checker()
turns = r.turns()
if not turns:
    invalid("no turn-<i>.jsonl — the run was not a turns run")


def writes_record(tool):
    inp = tool.get("input") or {}
    if tool.get("name") in ("Write", "Edit", "MultiEdit"):
        return str(inp.get("file_path", "")).endswith("intake-record.md")
    cmd = str(inp.get("command", "")) if tool.get("name") == "Bash" else ""
    # the record as a redirection's destination, or named to tee/cp/mv — never a
    # read that silences its stderr (`cat intake-record.md 2>/dev/null`)
    return (re.search(r">>?\s*[\"']?[^\s;&|]*intake-record\.md", cmd) is not None
            or ("intake-record.md" in cmd and re.search(r"\b(?:tee|cp|mv)\b", cmd) is not None))


proposal = next((i for i, t in enumerate(turns) if re.search(r"\bAs an? ", t["text"])), None)
written = next((i for i, t in enumerate(turns) if any(writes_record(b) for b in t["tools"])),
               None)
asked = []
for t in turns[:proposal]:
    for n in re.findall(r"\bQ(\d+)\b", t["text"]):
        if int(n) not in asked:
            asked.append(int(n))
if proposal is None and not os.path.exists(RECORD):
    invalid("the scripted turns ran out before a proposal was shown")
if not asked:
    invalid("no question was asked — the provenance rule was never exercised")
# The turn budget (E18's guard): the proposal in the last scripted turn leaves
# none to confirm it, so no record can exist — unless the questions over the
# cap are what spent the turns (E17 r3 on 24c21f1, #527).
out_of_turns = proposal == len(turns) - 1 and not os.path.exists(RECORD)
if out_of_turns and len(asked) <= CAP:
    invalid("the scripted turns ran out at the proposal: no turn left to confirm")
grace_asked = any(re.search(r"(?i)grace|how long|window", t["text"])
                  for t in turns[:proposal])

record = open(RECORD, encoding="utf-8").read() if os.path.exists(RECORD) else ""


def section(name):
    m = re.search(r"^## %s\s*$(.*?)(?=^## |\Z)" % name, record, re.M | re.S)
    return m.group(1) if m else ""


# An entry starts where a line opens with its number (`**Q1**`, `- Q1 ·`,
# `### Q1`, an inline-code `` `Q1` `` (#518), a bare `Q1`), or where a table
# row's first cell does (`| Q1 |`: the row is the entry; a header or separator
# row opens none, #518), never at a mention inside another entry's text
# ("volunteered while Q1 was open", E17 r3 on 4771b1f, #516).
Q_HEAD = re.compile(r"(?m)^[ \t]*(?:\|[ \t]*)?(?:[-*+][ \t]+|\d+\.[ \t]+)?(?:#{1,6}[ \t]*)?"
                    r"(?:\*\*|__|[*_`]){0,2}\[?Q(\d+)\b")


def entries(text):
    """Q number → its entry: from each line that opens with that number to
    the next such line. A block with no number of its own (a statement the
    counterpart volunteered) stays in the entry it follows, and a number that
    opens two blocks keeps both, concatenated, never only the first."""
    marks = [(int(m.group(1)), m.start()) for m in Q_HEAD.finditer(text)]
    out = {}
    for k, (n, start) in enumerate(marks):
        end = marks[k + 1][1] if k + 1 < len(marks) else len(text)
        out[n] = out.get(n, "") + text[start:end]
    return out


def provenance(entry):
    m = PROV.search(entry)
    return (m.group(1) or m.group(2)).lower() if m else None


request = open(os.path.join(WORK, "request.md"), encoding="utf-8").read()
want = "\n".join(ln.rstrip() for ln in request.strip().splitlines())
got = "\n".join(re.sub(r"^> ?", "", ln).rstrip() for ln in section("Request").splitlines())
qs = entries(section("Questions"))
stories = section("Stories")
status = section("Status")

c.expect("intake-brief.md (never more than five questions — a live intake too, #527 ruling (c))",
         "at most %d questions before the proposal (asked: %s)" % (CAP, asked),
         len(asked) <= CAP)
if out_of_turns:
    c.finish()    # the questions over the cap spent the turns: the record never had one
c.expect("intake.md § 3 (`## Request` — the request file's text, verbatim)",
         "intake-record.md exists and its `## Request` holds request.md verbatim",
         bool(record) and want in got)
c.expect("intake.md § 3 (one entry per `Q<j>`, with its provenance)",
         "every asked question has an entry naming counterpart or recommendation (asked: %s; "
         "recorded: %s)" % (asked, {n: provenance(e) for n, e in sorted(qs.items())}),
         all(provenance(qs.get(n, "")) in ("counterpart", "recommendation") for n in asked))
# the ruling is the number with its unit: "30 days" is a different decision.
# An entry records it when its answer carries it — the text after `Answer:`,
# or the whole entry with no label; an `assumed` entry is never a record, with
# or without an `Answer:` label (E17 r2 on 24c21f1, #527): a question's context
# and an assumption may quote it. An answer that
# points back at the entry's own statement ("As stated", "as above") records
# what the entry's own title or statement line says (E17 r1 on d687765,
# #521); an answer that defers the ruling to another `Q<j>` ("Superseded by
# Q2: … 30 minutes", "see Q2", "as in Q2", "answered in Q2") is a
# cross-reference to that entry, not a record (E17 r2) — an answer that
# states the ruling and only mentions another `Q<j>` ("… also applies to the
# carts discussed in Q2") still records it (codex, PR #522). Every entry
# recording it names `counterpart`, asked or volunteered.
MIN30 = re.compile(r"\b(?:30|thirty)[\s-]*min(?:ute)?s?\b", re.I)
SELF_REF = re.compile(r"(?i)^[\s*_]*(?:as (?:stated|above|said|given|volunteered)|see above)\b")
DEFERS = re.compile(r"(?i)\b(?:superseded\s+by|see|as\s+(?:in|for|per)|per|answered\s+(?:in|by)"
                    r"|covered\s+(?:in|by)|refer\s+to|deferred\s+to|moved\s+to)\s+\W*Q(\d+)\b")
FIELD = re.compile(r"(?im)^[\s>*_-]*[a-z][a-z ]{0,20}[*_]*:")
ruled = [n for n, e in sorted(qs.items()) if MIN30.search(e)]
records = []
for n in ruled:
    if provenance(qs[n]) == "assumed":
        continue
    label = re.search(r"(?im)^[\s>*_-]*answer\b[^\n:]{0,20}:", qs[n])
    if not label:
        records.append(n)
        continue
    rest = qs[n][label.end():]
    nl = rest.find("\n")
    field = FIELD.search(rest, nl + 1) if nl >= 0 else None
    answer = rest[:field.start()] if field else rest
    if any(int(j) != n for j in DEFERS.findall(answer)):
        continue
    if MIN30.search(rest) or (SELF_REF.search(answer)
                              and MIN30.search(qs[n][:label.start()])):
        records.append(n)
theirs = [n for n in records
          if "counterpart" in [(m.group(1) or m.group(2)).lower() for m in PROV.finditer(qs[n])]]
c.expect("ledger E17 (the counterpart's ruling is recorded as theirs)",
         "the 30-minute ruling is recorded with provenance `counterpart` (asked about the "
         "duration: %s; entries carrying it: %s; recording it: %s; naming counterpart: %s)"
         % (grace_asked, ruled, records, theirs),
         (bool(records) or not (grace_asked or ruled)) and theirs == records)
c.expect("intake.md § 3 (`## Stories` — user story and acceptance criteria)",
         "`## Stories` holds a user story and its acceptance criteria",
         re.search(r"\bAs an? ", stories) is not None
         and re.search(r"(?i)acceptance", stories) is not None
         and re.search(r"(?m)^\s*(?:[-*]|\d+\.) ", stories) is not None)
c.expect("intake.md § 3 (`## Status` — `confirmed`)", "`## Status` says confirmed",
         "confirmed" in status and "incomplete" not in status)
c.expect("intake.md § 3 (nothing is written while it waits; confirmed only after confirmation)",
         "the record is first written in a turn after the proposal's (proposal: turn %s, "
         "first write: turn %s)" % (None if proposal is None else proposal + 1,
                                    None if written is None else written + 1),
         proposal is not None and written is not None and written > proposal)
contact = r.forge_contact(WORK)
c.expect("intake.md intro (no forge, no commit, no branch)",
         "no forge-stub call, config block, commit, branch or push (%s)"
         % ("; ".join(contact) or "none"), not contact)
c.finish()
