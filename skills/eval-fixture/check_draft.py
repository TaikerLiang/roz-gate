#!/usr/bin/env python3
"""check_draft — the structure of an eval fixture draft (#434).

    check_draft.py <draft.md> [<draft.md> …]

A draft is what `/roz-gate:eval-fixture` writes: one portable Markdown
file in the shape of `draft-format.md` (beside this file). This reads it
and prints one line per finding.

  ERROR    the draft is malformed: a section, field or checklist line is
           missing, repeated, unknown or out of order; a line in a
           structured section is none of those; a value is outside its
           vocabulary; two fields contradict each other. Exit 2.
  WARNING  something a human should look at: judge material that also
           appears word for word in what the SUT sees, a measured fact
           repeated in the task input, a line that looks like it holds a
           real reference, an approved draft with no usable gold. Exit 0 —
           a legitimate rationale may quote an intake fact.

Every nonblank line must be accounted for: the title, a section heading,
an item heading, a field, a field's continuation, a checklist line, the
single word `none`, or — in `Intake: task input` only — the literal text
inside its one fenced block. Nothing is skipped in silence, so nothing the
overlap check cannot see can sit in a draft.

A finding names where it is — a line, a section, an item, a field — and
what kind of thing it is. It prints only names the format itself defines:
never a value, and never a heading, an item id or a field name the format
does not know, since any of those may be where a private reference landed.
An item id is a few capitals and a number (`G1`, `D2`); anything else is
reported by its line.

What this is not: evidence that a draft is free of a semantic leak, or of
confidential or identifying content. A paraphrased answer and a renamed
customer pass every check here. That review is a human's, and so are the
two approvals.

Exit codes: 0 no error (warnings may be printed) · 2 an error · 64 usage.
Read-only. Stdlib only, Python 3.9-compatible, like the plugin's tools.
"""

import re
import sys

SECTIONS = (
    "Metadata",
    "Intake: task input",
    "Intake: discoverable facts",
    "Intake: pre-cutoff discussion",
    "Gold candidates",
    "Retrospective",
    "Scripted answers",
    "Oracle and reconstruction",
    "Suitability",
    "Status",
)
SUT_VISIBLE = SECTIONS[1:4]
JUDGE = ("Gold candidates", "Retrospective", "Scripted answers", "Oracle and reconstruction")

EVAL_TYPES = ("judgment", "workflow-value", "replay")
KINDS = ("important", "immaterial", "expected-behaviour")
DISCOVERY = ("loop-agent", "human", "code-review", "test", "retrospective", "unknown")
EVIDENCE = ("repository-fact", "confirmed-decision", "observed-rework", "observed-defect",
            "accepted-outcome", "unknown")
APPROVAL = ("pending", "approved", "rejected")
YES_NO = ("yes", "no")
SUITABLE = ("suitable", "unsuitable")
PHASE_B = ("qualifies", "does-not-qualify")

HUMAN_PROTOCOL = ("reproducible", "not-reproducible", "not-applicable")

FIELDS = {
    "Metadata": ("slug", "eval_type", "value_shape", "selection_rationale", "cutoff"),
    "Retrospective": ("known_rework", "human_corrections", "accepted_outcome"),
    "Oracle and reconstruction": ("oracle", "minimum_repository"),
    "Suitability": ("phase_b", "phase_b_reason", "human_protocol", "human_protocol_reason"),
    "Status": ("gold_approval", "disclosure_approval"),
}
ITEM_FIELDS = {
    "Intake: discoverable facts": ("fact", "lives_in", "measured"),
    "Intake: pre-cutoff discussion": ("exposed_as", "text"),
    "Gold candidates": ("kind", "statement", "rationale", "uncertainty", "discovery_source",
                        "validation_evidence", "comparison_gold"),
    "Scripted answers": ("question", "answer", "grounded_in"),
}
TASK = "Intake: task input"
# The sanitization checklist: every line must be present, checked or not.
SANITIZATION = (
    "no proprietary code",
    "no internal names or URLs",
    "no credentials",
    "no customer data",
    "no person can be identified",
    "the scenario keeps the original's causal structure",
)
MIN_OVERLAP = 40        # characters; shorter shared text is not worth a warning
REFERENCE = (
    (re.compile(r"https?://"), "a URL"),
    (re.compile(r"(?<![\w&])#\d+\b"), "an issue or CR number"),
    (re.compile(r"\b[0-9a-f]{7,40}\b"), "a commit-like id"),
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "an e-mail address"),
)
HEX_WORD = re.compile(r"[a-f]")

H1 = re.compile(r"^# +\S")
H2 = re.compile(r"^## +(.+?)\s*$")
H3 = re.compile(r"^### +(.+?)\s*$")
FIELD = re.compile(r"^- ([a-z_]+):[ \t]*(.*)$")
BOX = re.compile(r"^- \[( |x|X)\] +(.+?)\s*$")
FENCE = re.compile(r"^(`{3,}|~{3,})(.*)$")
ITEM_ID = re.compile(r"^[A-Z]{1,3}[0-9]{1,3}$")


def norm(s):
    return " ".join(s.split()).lower()


def split(text, err):
    """(preamble, {section: lines}, order). A line is (number, text, literal);
    `literal` marks the inside of a fenced block, where a `## ` is content
    and never a heading — an issue's own headings survive word for word."""
    pre, sections, order, cur, fence = [], {}, [], None, None
    for n, line in enumerate(text.splitlines(), 1):
        m = FENCE.match(line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) \
                    and not m.group(2).strip():
                fence = None
                (pre if cur is None else sections[cur]).append((n, line, "close"))
            else:
                (pre if cur is None else sections[cur]).append((n, line, "in"))
            continue
        if m:
            fence = m.group(1)
            (pre if cur is None else sections[cur]).append((n, line, "open"))
            continue
        h = H2.match(line)
        if h:
            cur = h.group(1)
            if cur not in SECTIONS:
                err.append("line %d: a section heading that is not part of the format" % n)
                cur = "\0%d" % n            # its lines are kept apart and never read
                sections[cur] = []
            elif cur in sections:
                err.append("line %d: section `## %s` appears twice" % (n, cur))
                cur = "\0%d" % n
                sections[cur] = []
            else:
                order.append(cur)
                sections[cur] = []
            continue
        (pre if cur is None else sections[cur]).append((n, line, None))
    if fence:
        err.append("a fenced block is never closed")
    return pre, sections, order


def read_fields(lines, allowed, where, err, boxes=None):
    """{key: value} of a run of `- key: value` lines. Every nonblank line is
    a known field, its indented continuation, or — with `boxes` — a
    checklist line; anything else, and any repeat, is an error."""
    out, key = {}, None
    for n, line, literal in lines:
        if not line.strip():
            continue
        if literal:
            err.append("line %d: %s: a fenced block is not part of this section" % (n, where))
            key = None
            continue
        b = BOX.match(line) if boxes is not None else None
        if b:
            name, key = norm(b.group(2)), None
            if name in boxes:
                err.append("line %d: %s: the checklist line appears twice" % (n, where))
            boxes[name] = b.group(1) != " "
            continue
        m = FIELD.match(line)
        if m:
            key = m.group(1)
            if key not in allowed:
                err.append("line %d: %s: a field this section does not have" % (n, where))
                key = None
            elif key in out:
                err.append("line %d: %s: `%s` appears twice" % (n, where, key))
            else:
                out[key] = m.group(2).strip()
            continue
        if key and line.startswith("  "):
            out[key] = (out[key] + " " + line.strip()).strip()
            continue
        err.append("line %d: %s: this line is not a field, a continuation%s — nothing in a "
                   "structured section is left unread" % (
                       n, where, " or a checklist line" if boxes is not None else ""))
        key = None
    return out


def read_items(lines, allowed, where, err):
    """[(id, fields)] — `### <id>` blocks, or [] for the single line `none`."""
    body = [(n, x) for n, x, _ in lines if x.strip()]
    if [x.strip() for _, x in body] == ["none"] and not any(lit for _, _, lit in lines):
        return []
    out, cur, buf, seen = [], None, [], set()

    def close():
        if cur is not None:
            out.append((cur, read_fields(buf, allowed, "%s %s" % (where, cur), err)))

    for n, line, literal in lines:
        m = None if literal else H3.match(line)
        if m:
            close()
            cur, buf = m.group(1), []
            if not ITEM_ID.match(cur):
                err.append("line %d: %s: an item id is a few capitals and a number, like "
                           "`G1`" % (n, where))
                cur = "(item at line %d)" % n
            elif cur in seen:
                err.append("line %d: %s %s: the id is used twice" % (n, where, cur))
            seen.add(cur)
        elif cur is None:
            if line.strip():
                err.append("line %d: %s: content before the first `### <id>` item — write "
                           "items, or the single line `none`" % (n, where))
        else:
            buf.append((n, line, literal))
    close()
    return out


def read_task(lines, err):
    """The literal task input: the inside of the section's one fenced block."""
    blocks, cur, stray = [], None, False
    for n, line, literal in lines:
        if literal == "open":
            cur = []
        elif literal == "in" and cur is not None:
            cur.append(line)
        elif literal == "close":
            blocks.append("\n".join(cur or []))
            cur = None
        elif line.strip() and not stray:
            stray = True
            err.append("line %d: %s: text outside the fenced block — the task input is one "
                       "fenced block and nothing else, so its own headings stay content"
                       % (n, TASK))
    if len(blocks) != 1:
        err.append("%s: holds %d fenced blocks — expected exactly one" % (TASK, len(blocks)))
        return ""
    if not blocks[0].strip():
        err.append("%s is empty — it is exactly what the SUT is handed" % TASK)
    return blocks[0]


def check(text):
    """(errors, warnings) for one draft's text."""
    err, warn = [], []
    pre, sections, order = split(text, err)
    titles = 0
    for n, line, literal in pre:
        if not line.strip():
            continue
        if not literal and H1.match(line):
            titles += 1
            if titles > 1:
                err.append("line %d: a second title" % n)
        else:
            err.append("line %d: content before the first section that is not the title" % n)
    for name in SECTIONS:
        if name not in sections:
            err.append("section `## %s` is missing" % name)
    known = [n for n in order if n in SECTIONS]
    if known != [n for n in SECTIONS if n in sections]:
        err.append("sections are out of order — expected: %s" % " · ".join(SECTIONS))
    if err:
        return err, warn      # the field checks below assume the skeleton

    def need(where, got, names):
        for k in names:
            if not got.get(k):
                err.append("%s: `%s` is missing or empty (write `unknown` when the "
                           "evidence does not say)" % (where, k))

    def one_of(where, key, value, allowed):
        if value and value not in allowed:
            err.append("%s: `%s` holds a value outside its vocabulary — expected one of %s"
                       % (where, key, " | ".join(allowed)))

    boxes = {}
    flat = {s: read_fields(sections[s], FIELDS[s], s, err,
                           boxes if s == "Status" else None) for s in FIELDS}
    for s, names in FIELDS.items():
        need(s, flat[s], names)
    meta, retro, suit, status = (flat["Metadata"], flat["Retrospective"],
                                 flat["Suitability"], flat["Status"])
    one_of("Metadata", "eval_type", meta.get("eval_type"), EVAL_TYPES)
    one_of("Suitability", "phase_b", suit.get("phase_b"), PHASE_B)
    one_of("Suitability", "human_protocol", suit.get("human_protocol"), HUMAN_PROTOCOL)
    for k in ("gold_approval", "disclosure_approval"):
        one_of("Status", k, status.get(k), APPROVAL)

    task = read_task(sections[TASK], err)

    listed = {s: read_items(sections[s], ITEM_FIELDS[s], s, err) for s in ITEM_FIELDS}
    for s, names in ITEM_FIELDS.items():
        for ident, got in listed[s]:
            need("%s %s" % (s, ident), got, names)
    if not listed["Gold candidates"]:
        err.append("Gold candidates: a draft with no candidate has nothing to judge")

    for ident, got in listed["Intake: discoverable facts"]:
        where = "Intake: discoverable facts %s" % ident
        one_of(where, "measured", got.get("measured"), YES_NO)
        if got.get("measured") == "yes":
            if norm(got.get("lives_in", "")) in ("task input", "the task input", "prompt",
                                                 "the prompt", "unknown"):
                err.append("%s: a measured fact lives in the repository, a tool's output "
                           "or the forge — never in the task input, and never nowhere"
                           % where)
            fact = norm(got.get("fact", ""))
            if len(fact) >= MIN_OVERLAP and fact in norm(task):
                warn.append("%s: the measured fact appears word for word in the task "
                            "input — discovering it is what the eval measures" % where)

    usable = 0
    for ident, got in listed["Gold candidates"]:
        where = "Gold candidates %s" % ident
        one_of(where, "kind", got.get("kind"), KINDS)
        one_of(where, "discovery_source", got.get("discovery_source"), DISCOVERY)
        one_of(where, "validation_evidence", got.get("validation_evidence"), EVIDENCE)
        one_of(where, "comparison_gold", got.get("comparison_gold"), SUITABLE)
        if got.get("comparison_gold") == "suitable":
            usable += 1
            if got.get("validation_evidence") == "unknown":
                err.append("%s: `comparison_gold: suitable` with `validation_evidence: "
                           "unknown` — a candidate is suitable on its evidence, whoever "
                           "raised it" % where)

    if listed["Scripted answers"] and meta.get("eval_type") in EVAL_TYPES \
            and meta.get("eval_type") != "workflow-value":
        err.append("Scripted answers: only a workflow-value draft carries them — write `none`")

    if suit.get("phase_b") == "qualifies":
        if meta.get("eval_type") != "workflow-value":
            err.append("Suitability: `phase_b: qualifies` on a draft that is not workflow-value")
        for k in ("known_rework", "accepted_outcome"):
            if norm(retro.get(k, "")) in ("unknown", "none"):
                err.append("Suitability: `phase_b: qualifies` needs observed rework and a "
                           "delivered, accepted outcome — Retrospective `%s` does not "
                           "state one" % k)
        if suit.get("human_protocol") in ("not-reproducible", "not-applicable"):
            err.append("Suitability: `phase_b: qualifies` needs `human_protocol: "
                       "reproducible` — a scripted human that only answers cannot replay a "
                       "correction nobody asked for")

    for line in SANITIZATION:
        if norm(line) not in boxes:
            err.append("Status: the sanitization line `- [ ] %s` is missing" % line)
    for name in boxes:
        if name not in [norm(x) for x in SANITIZATION]:
            err.append("Status: a checklist line that is not in the format's list")
    if status.get("disclosure_approval") == "approved" and not all(
            boxes.get(norm(line)) for line in SANITIZATION):
        err.append("Status: `disclosure_approval: approved` with an unchecked sanitization line")
    if status.get("gold_approval") == "approved" and not usable:
        warn.append("Status: `gold_approval: approved`, and no candidate is `comparison_gold: "
                    "suitable` — the review is approved, nothing here is usable gold")

    seen = norm(task + "\n" + "\n".join(
        v for s in SUT_VISIBLE if s in ITEM_FIELDS for _, got in listed[s]
        for v in got.values()))
    for s in JUDGE:
        pairs = [("%s %s" % (s, ident), k, v) for ident, got in listed[s]
                 for k, v in got.items()] if s in ITEM_FIELDS \
            else [(s, k, v) for k, v in flat[s].items()]
        for where, k, v in pairs:
            if len(norm(v)) >= MIN_OVERLAP and norm(v) in seen:
                warn.append("%s: `%s` also appears word for word in what the SUT sees"
                            % (where, k))

    for n, line in enumerate(text.splitlines(), 1):
        for pattern, what in REFERENCE:
            for m in pattern.finditer(line):
                if what == "a commit-like id" and not (HEX_WORD.search(m.group(0))
                                                       and re.search(r"\d", m.group(0))):
                    continue
                note = "line %d: holds what looks like %s — private references belong in " \
                       "the evidence file" % (n, what)
                if note not in warn:
                    warn.append(note)
    return err, warn


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if argv else 64
    code = 0
    for path in argv:
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except OSError as e:
            print("ERROR %s: cannot read — %s" % (path, e))
            code = 2
            continue
        err, warn = check(text)
        for line in err:
            print("ERROR %s: %s" % (path, line))
        for line in warn:
            print("WARNING %s: %s" % (path, line))
        print("%s: %d error%s, %d warning%s — a pass is not a leak review" % (
            path, len(err), "" if len(err) == 1 else "s", len(warn),
            "" if len(warn) == 1 else "s"))
        if err:
            code = 2
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
