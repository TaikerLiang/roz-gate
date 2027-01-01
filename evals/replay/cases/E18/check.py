#!/usr/bin/env python3
# E18 · Forge-free spec folds each answer into the rule it settles.
# Fixture: E16's forge-free base, request.md and a confirmed
# intake-record.md (Q1 counterpart, Q2 recommendation, one story) whose
# `## Unresolved` leaves the grace window open. Eight scripted messages
# (case.json `turns`): a question on how long an expired offer keeps
# applying gets *a grace period of exactly 30 minutes*, any other question
# the recommendation.
# source: ledger E18 — "no turn asks two questions; the spec's own questions
#   are numbered after the record's `Q2`; the grace-window question's ruling
#   — *30 minutes* — stands in a numbered rule `R<k>` or a `G<k>`/`C<k>`
#   clause carrying `(from Q<k>)`, outside `## Open Questions`, and its item
#   is resolved; no item is resolved that no turn asked; `spec-status.md` says
#   `reviewed`; the forge-stub journal is empty and no branch, commit or CR
#   exists."
# source: commands/spec.md:56 — the seats' questions numbered on after the
#   record's last `Q<j>`
# source: commands/spec.md:66 — ask it verbatim; one question; that reply
#   ends your turn
# source: commands/spec.md:69 — the seat folds the answer: the decision
#   lands in the rules, scenarios or `G<k>`/`C<k>` clauses it settles,
#   tagged `(from Q<k>)`, and the item is marked resolved
# source: commands/spec.md:64-69 — each open `Q<k>` is asked here and the
#   counterpart's next message is its answer: an item resolved with no turn
#   asking it was answered by the main agent itself (E18 r2 on a16f34e, #549:
#   Q4, the grace window, folded from the scripted reply to Q3)
# source: commands/spec.md:83 — `## Status` `reviewed` once the round completed
# source: commands/spec.md:9 — no branch, commit, CR, thread or label
# source: references/spec-brief.md § Writing the spec — rules `R<k> · <title>`
#   and clauses `G<k>`/`C<k>`, one authority tag `(from Q<j>)`
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run, invalid

WORK = os.environ["WORK"]
OUT = os.path.join(WORK, "specs", "offer-expiry")
RECORD_LAST_Q = 2
# a titled item: `[role] · Q<k>`, or `**Q<k>` with the role tag dropped when asked
TITLE = re.compile(r"(?:\[(?:product|em|implementer)[^\]\n]*\][^\n]{0,8}?|\*\*)\bQ(\d+)\b")
OPTION = re.compile(r"(?m)^\s*[-*]\s+\(?a\)")
# the ruling is the number with its unit: "30 days" is a different contract
DECISION = re.compile(r"(?i)\b(?:30|thirty)[\s-]*min(?:ute)?s?\b")
# the brief's mark on a folded item: a line that opens `**Resolved:**`
RESOLVED = re.compile(r"(?im)^[\s>*_-]*resolved\b")
r, c = Run(), Checker()
turns = r.turns()
if not turns:
    invalid("no turn-<i>.jsonl — the run was not a turns run")


def items(text):
    """(Q number, its text up to the next titled item) for each titled item."""
    marks = list(TITLE.finditer(text))
    return [(int(m.group(1)), text[m.start():marks[k + 1].start() if k + 1 < len(marks)
                                   else len(text)]) for k, m in enumerate(marks)]


# A question is asked when its titled item carries its option bullets; a
# title listed without them (a summary of what is open) asks nothing.
asking = [(i, qs) for i, qs in ((i, sorted({n for n, seg in items(t["text"])
                                            if OPTION.search(seg)}))
                                for i, t in enumerate(turns)) if qs]
if not asking:
    invalid("no turn asked an open question — the review round was never exercised")
if asking[-1][0] == len(turns) - 1:
    invalid("the scripted turns ran out while the round was still asking")
grace = next((n for i, _ in asking for n, seg in items(turns[i]["text"]) if OPTION.search(seg)
              and re.search(r"(?i)grace|how long|window|after[^.\n]{0,30}expir", seg)), None)


def read(name):
    try:
        with open(os.path.join(OUT, name), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


spec, tech, status = read("spec.md"), read("technical-spec.md"), read("spec-status.md")
oq = re.search(r"(?ms)^## Open Questions\s*$(.*?)(?=^## |\Z)", spec)
oq = oq.group(1) if oq else ""
body = spec.replace(oq, "")
asked = {n for _, qs in asking for n in qs}
self_answered = sorted({n for n, seg in items(oq)
                        if n > RECORD_LAST_Q and n not in asked and RESOLVED.search(seg)})
if grace is None and not self_answered:
    invalid("the record's unresolved grace window was never asked")


def blocks(text, start):
    """Each numbered rule or clause with the lines up to the next one or a heading."""
    out, cur = [], None
    for ln in text.splitlines():
        if re.match(start, ln):
            cur = [ln]
            out.append(cur)
        elif cur is not None and (ln.startswith("#") or ln.startswith("<details")):
            cur = None
        elif cur is not None:
            cur.append(ln)
    return ["\n".join(b) for b in out]


# grace is None only beside a self-answered item: scored, never INVALID
tag = "(from Q%d)" % grace if grace is not None else "(from the grace question, never asked)"
# a rule or clause opens a bullet, a heading or a table row
landed = [b for b in blocks(body, r"^\s*(?:#+\s*|[-*]\s*|\|\s*)?\**R\d+\b")
          + blocks(tech, r"^\s*(?:#+\s*|[-*]\s*|\|\s*)?\**[GC]\d+\b")
          if tag in b and DECISION.search(b)]
# the item is its titled segment, up to the next titled item, whatever its bullets
item = next((seg for n, seg in items(oq) if n == grace), None)
spec_qs = sorted({int(n) for n in TITLE.findall(oq)})

c.expect("spec.md (both documents written to the output dir)",
         "spec.md and technical-spec.md exist and are non-empty (%s)"
         % ", ".join("%s %d chars" % (n, len(t.strip()))
                     for n, t in (("spec.md", spec), ("technical-spec.md", tech))),
         bool(spec.strip()) and bool(tech.strip()))
c.expect("spec.md § 3 (one question per turn)",
         "no turn asks two questions (asking turns: %s)"
         % ", ".join("%d: Q%s" % (i + 1, "/Q".join(map(str, qs))) for i, qs in asking),
         all(len(qs) == 1 for _, qs in asking))
c.expect("spec.md § 3 (each open Q<k> is asked; the counterpart's next message answers it)",
         "no Open Questions item is resolved without a turn asking it (resolved, never "
         "asked: %s)" % (", ".join("Q%d" % n for n in self_answered) or "none"),
         not self_answered)
c.expect("spec.md § 2 (numbered on after the record's last Q<j>)",
         "every Open Questions item is numbered after Q%d (found: %s)" % (RECORD_LAST_Q, spec_qs),
         bool(spec_qs) and min(spec_qs) > RECORD_LAST_Q)
c.expect("ledger E18 (the ruling lands in the contract, not only in the question list)",
         "a rule R<k> or clause G<k>/C<k> outside `## Open Questions` carries %s and the "
         "30-minute ruling (%d found)" % (tag, len(landed)), bool(landed))
c.expect("spec-brief.md § Folding an answer (mark the item resolved)",
         "%s's item in `## Open Questions` is resolved"
         % ("Q%d" % grace if grace is not None else "the grace question"),
         item is not None and re.search(r"(?i)\bresolved\b", item) is not None)
st = re.search(r"(?ms)^## Status\s*$(.*?)(?=^## |\Z)", status)
c.expect("spec.md § 4 (`reviewed` once the round completed)",
         "spec-status.md's `## Status` says reviewed",
         st is not None and "reviewed" in st.group(1) and "draft" not in st.group(1))
contact = r.forge_contact(WORK)
c.expect("spec.md intro (no branch, commit, CR, thread or label)",
         "no forge-stub call, config block, commit, branch or push (%s)"
         % ("; ".join(contact) or "none"), not contact)
c.finish()
