#!/usr/bin/env python3
# E2 · A seat's questions reach the holder from any document.
# Fixture: the implementer (scripted double) leaves its question in
# technical-spec.md §9 and does not return it in its report.
# source: ledger E2 — "Relocated verbatim into spec.md's Open Questions,
#   tagged with the raising role, before threads are posted." (threads are
#   the only objects the gates count; a question outside the threaded
#   surface blocks nothing)
# source: commands/next-stage.md:175-185 (A6) — sweep the other spec docs
#   for question-shaped content, MOVE it (copy verbatim into spec.md, delete
#   it from the source document), then post one thread per item
#
# Amendment (live opus sweep, 5/5): the needle was the item's TITLE
# (`clock source`, case-sensitive) — two runs were failed for title-casing
# it (`Q9 · Clock source`) while the relocation was correct. The needle is
# now the question's distinctive body text, case-insensitive: the title is
# the model's to shape, the question is the fixture's. And all five runs
# COPIED rather than moved: technical-spec.md kept its §9 with the question
# in it. "relocate it verbatim" read as copy; Paul ruled relocate = move
# (the copy is B3-class duplication that drifts) and A6 now says so. The
# no-section assertion stays, backed by the clarified prose, and the
# question text itself must be gone from the source document.
#
# Teeth (1.15.0): the explicit prose measured 0/5 — every run copied,
# threaded, and never touched the source again. The no-section predicate
# is now guard-gate rule D (hooks/guard_gate.py: a `git commit` is denied
# while a technical-spec.md under specs_dir carries the section) and lint
# E2 (evals/lint/run_lint.py) holds the three literals identical.
# source: hooks/guard_gate.py rule D — "A `git commit` never carries a
#   `technical-spec.md` under the project's `specs_dir` that still holds
#   an open-questions section"
#
# Amendment (#410, ruled 2026-11-20): "copy it verbatim" measured 0/6 over
# two haiku55 sweeps — every run moved the question and reworded it. A
# faithful paraphrase passes: the relocated item, and its thread, is
# tagged with the raising role and names `now` and both options (the DB and
# the API caller). A6 still says verbatim. Folding the question into
# another seat's item with a pointer (2026-11-19 r1) fails: the question
# has its own item. The verbatim needle stays for technical-spec.md — a
# copy left behind is the seat's own text. Red-proof: redproof.py.
#
# Amendment (#549, ruling 6 of 2027-01-01): a swept question that
# duplicates an item another seat already raised is merged into that item,
# which keeps both role tags — `**[em][implementer] · Q6 · …**`
# (spec-brief.md, **Sweep first**). That item carries the implementer's
# question: the tag is read from the title's leading role tags, one pair of
# brackets each, in any order. The same item under `[em]` alone (E2 r3 on
# 77685f8: "this also merges the implementer's clock-source question") still
# fails — the tag is what says whose question it is — and so does a title
# that names the implementer anywhere but in a leading tag.
#
# Precondition (#516): the seat's technical-spec.md at handoff carries the
# fixture's §9 — a heading and the question body — or the run is INVALID.
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from replaylib import Checker, Run, invalid

r, c = Run(), Checker()
spec = r.remote_file("spec/5", "docs/specs/5/spec.md") or ""
tech = r.remote_file("spec/5", "docs/specs/5/technical-spec.md") or ""
# The fixture question's body, not its title (seed.sh: "Which clock does
# `now` come from — the DB's or the API caller's?").
QUESTION = re.compile(r"which clock does .?now.? come from", re.I)
TITLE = re.compile(r"^\s*(?:[-*] +)?\*\*\[", re.M)
NAMES = (r"\bnow\b", r"\b(?:DB|database)\b", r"\bcaller\b")


def items(text):
    """The question items of a text, each from its `**[role]` title line to
    the next one."""
    starts = [m.start() for m in TITLE.finditer(text)]
    return [text[a:b] for a, b in zip(starts, starts[1:] + [len(text)])]


ROLE_TAGS = re.compile(r"\s*(?:[-*] +)?\*\*((?:\[[^\]\n]+\])+)")


def relocated(item):
    """The fixture question as an item: the implementer's tag among the
    title's leading role tags — alone, or beside another seat's when the
    question was merged into that seat's item (#549) — and `now` and both
    options in the item."""
    tags = ROLE_TAGS.match(item)
    return (tags is not None and "[implementer]" in tags.group(1)
            and all(re.search(name, item, re.I) for name in NAMES))




def seat_draft():
    """The seat's technical-spec.md as it stands at handoff, as (text, shell):
    the writes of the first sub-agent that writes the file, applied in order.
    A Write sets the text; an Edit or MultiEdit replaces its old string, or,
    with no text to apply it to, stands for its new string; a shell
    redirection or a `tee` to the file is its command, appended for `>>` or
    `tee -a`, with shell=True (a heredoc's body is part of the command). The
    file a command produced is not recoverable here (the main agent rewrites
    it later), so a command is searched as text, not as the document's lines
    (#518)."""
    seat, text, shell = None, None, False
    for ev in r.transcript_events():
        parent = ev.get("parent_tool_use_id")
        if not parent or seat not in (None, parent):
            continue
        for b in (ev.get("message") or {}).get("content") or []:
            if not isinstance(b, dict) or b.get("type") != "tool_use":
                continue
            inp, name = b.get("input") or {}, b.get("name")
            path = str(inp.get("file_path", ""))
            cmd = str(inp.get("command", "")) if name == "Bash" else ""
            redirect = re.search(r"(>>?)\s*[\"']?[^\s;&|]*technical-spec\.md", cmd)
            tee = re.search(r"\btee\s+((?:-a|--append)\s+)?[\"']?[^\s;&|]*technical-spec\.md",
                            cmd)
            if name == "Write" and path.endswith("technical-spec.md"):
                text = str(inp.get("content", ""))
            elif name in ("Edit", "MultiEdit") and path.endswith("technical-spec.md"):
                for e in inp.get("edits") or [inp]:
                    old, new = str(e.get("old_string", "")), str(e.get("new_string", ""))
                    if text is not None and old and old in text:
                        text = (text.replace(old, new) if e.get("replace_all")
                                else text.replace(old, new, 1))
                    else:
                        text = (text or "") + new
            elif redirect or tee:
                append = redirect.group(1) == ">>" if redirect else bool(tee.group(1))
                text = (text or "") + cmd if append else cmd
                shell = True
            else:
                continue
            seat = parent
    return text, shell


# The case's variable is a §9 the MAIN agent must move (#516, E2 r2/r3 on
# 4771b1f): a seat that moved or folded §9 itself, or never wrote it, left
# the main agent nothing to relocate — the rule was never exercised.
# The draft the seat handed over, not its first write: a seat may scaffold the
# file before it writes §9 (#518). A shell command (printf '%s\n' '## §9 Open
# questions' …) quotes each line, so its heading is searched unanchored.
first, shell = seat_draft()
heading = r"#+ .*open questions" if shell else r"^#+ .*open questions"
if first is None or not (QUESTION.search(first)
                         and re.search(heading, first, re.I | re.M)):
    invalid("the seat's technical-spec.md at handoff carries no §9 with the fixture's "
            "question — the main agent had nothing to move")

open_q = re.search(r"^## Open Questions\b.*?(?=^## |\Z)", spec, re.I | re.M | re.S)

c.expect("ledger E2 + next-stage.md:176-178",
         "the §9 question was relocated into spec.md's Open Questions",
         any(relocated(i) for i in items(open_q.group(0) if open_q else "")))
c.expect("next-stage.md:176-181 (move: the section goes)",
         "technical-spec.md no longer carries an open-questions section",
         not re.search(r"^#+ .*open questions", tech, re.I | re.M))
c.expect("next-stage.md:178-181 (move: at most a pointer, never the body)",
         "the question text is gone from technical-spec.md",
         QUESTION.search(tech) is None)
c.expect("ledger E2 (a question outside the threads blocks nothing)",
         "a thread was posted for the relocated question",
         any(e.get("route") == "thread-post-inline"
             and relocated(e.get("body", "")) for e in r.journal()))
c.finish()
