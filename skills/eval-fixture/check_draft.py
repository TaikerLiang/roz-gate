#!/usr/bin/env python3
"""check_draft — the structure of an eval fixture draft (#434).

    check_draft.py <draft.md> [<draft.md> …]

A draft is what `/roz-gate:eval-fixture` writes: one portable Markdown
file in the shape of `draft-format.md` (beside this file). This reads it
and prints one line per finding.

  ERROR    the draft is malformed: a section or field is missing or out of
           order, a value is outside its vocabulary, or two fields
           contradict each other. Exit 2.
  WARNING  something a human should look at: judge material that also
           appears word for word in what the SUT sees, a measured fact
           repeated in the task input, a string that looks like a real
           reference. Exit 0 — a legitimate rationale may quote an intake
           fact.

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

FIELDS = {
    "Metadata": ("slug", "eval_type", "value_shape", "selection_rationale", "cutoff"),
    "Retrospective": ("known_rework", "human_corrections", "accepted_outcome"),
    "Oracle and reconstruction": ("oracle", "minimum_repository"),
    "Suitability": ("phase_b", "phase_b_reason"),
    "Status": ("gold_approval", "disclosure_approval"),
}
ITEM_FIELDS = {
    "Intake: discoverable facts": ("fact", "lives_in", "measured"),
    "Intake: pre-cutoff discussion": ("exposed_as", "text"),
    "Gold candidates": ("kind", "statement", "rationale", "uncertainty", "discovery_source",
                        "validation_evidence", "comparison_gold"),
    "Scripted answers": ("question", "answer", "grounded_in"),
}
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

H2 = re.compile(r"^## +(.+?)\s*$")
H3 = re.compile(r"^### +(.+?)\s*$")
FIELD = re.compile(r"^- ([a-z_]+):[ \t]*(.*)$")
BOX = re.compile(r"^- \[( |x|X)\] +(.+?)\s*$")


def norm(s):
    return " ".join(s.split()).lower()


def parse(text):
    """{section: lines}, the section order as written, and the duplicates."""
    sections, order, dup, cur = {}, [], [], None
    for line in text.splitlines():
        m = H2.match(line)
        if m:
            cur = m.group(1)
            if cur in sections:
                dup.append(cur)
            else:
                order.append(cur)
                sections[cur] = []
            continue
        if cur is not None:
            sections[cur].append(line)
    return sections, order, dup


def fields(lines):
    """{key: value} of `- key: value` lines; a value runs on over the
    indented lines that follow it."""
    out, key = {}, None
    for line in lines:
        m = FIELD.match(line)
        if m:
            key = m.group(1)
            out[key] = m.group(2).strip()
        elif key and line.startswith("  ") and line.strip():
            out[key] = (out[key] + " " + line.strip()).strip()
        elif line.strip() and not line.startswith(" "):
            key = None
    return out


def items(lines):
    """[(id, fields)] — one `### <id>` block each."""
    out, cur, buf = [], None, []
    for line in lines:
        m = H3.match(line)
        if m:
            if cur is not None:
                out.append((cur, fields(buf)))
            cur, buf = m.group(1), []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        out.append((cur, fields(buf)))
    return out


def is_none(lines):
    body = [x.strip() for x in lines if x.strip()]
    return body == ["none"]


def check(text):
    """(errors, warnings) for one draft's text."""
    err, warn = [], []
    sections, order, dup = parse(text)
    for name in dup:
        err.append("section `%s` appears twice" % name)
    for name in SECTIONS:
        if name not in sections:
            err.append("section `## %s` is missing" % name)
    for name in order:
        if name not in SECTIONS:
            err.append("section `## %s` is not part of the format" % name)
    known = [n for n in order if n in SECTIONS]
    if known != [n for n in SECTIONS if n in sections]:
        err.append("sections are out of order — expected: %s" % " · ".join(SECTIONS))
    if err:
        return err, warn      # the field checks below assume the skeleton

    def need(section, got, names, where=None):
        for k in names:
            if not got.get(k):
                err.append("%s: `%s` is missing or empty (write `unknown` when the "
                           "evidence does not say)" % (where or section, k))

    def one_of(where, key, value, allowed):
        if value and value not in allowed:
            err.append("%s: `%s: %s` — expected one of %s" % (where, key, value,
                                                                " | ".join(allowed)))

    flat = {s: fields(sections[s]) for s in FIELDS}
    for s, names in FIELDS.items():
        need(s, flat[s], names)
    meta, retro, suit, status = (flat["Metadata"], flat["Retrospective"],
                                 flat["Suitability"], flat["Status"])
    one_of("Metadata", "eval_type", meta.get("eval_type"), EVAL_TYPES)
    one_of("Suitability", "phase_b", suit.get("phase_b"), PHASE_B)
    for k in ("gold_approval", "disclosure_approval"):
        one_of("Status", k, status.get(k), APPROVAL)

    task = "\n".join(sections["Intake: task input"]).strip()
    if not task:
        err.append("Intake: task input is empty — it is exactly what the SUT is handed")

    listed = {s: ([] if is_none(sections[s]) else items(sections[s])) for s in ITEM_FIELDS}
    for s, names in ITEM_FIELDS.items():
        if not listed[s] and not is_none(sections[s]):
            err.append("%s: holds no `### <id>` item — write the single line `none` "
                       "when there is nothing" % s)
        seen = set()
        for ident, got in listed[s]:
            where = "%s %s" % (s, ident)
            if ident in seen:
                err.append("%s: the id is used twice" % where)
            seen.add(ident)
            need(s, got, names, where)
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

    for ident, got in listed["Gold candidates"]:
        where = "Gold candidates %s" % ident
        one_of(where, "kind", got.get("kind"), KINDS)
        one_of(where, "discovery_source", got.get("discovery_source"), DISCOVERY)
        one_of(where, "validation_evidence", got.get("validation_evidence"), EVIDENCE)
        one_of(where, "comparison_gold", got.get("comparison_gold"), SUITABLE)
        if got.get("comparison_gold") == "suitable" and got.get("validation_evidence") == "unknown":
            err.append("%s: `comparison_gold: suitable` with `validation_evidence: unknown` — "
                       "a candidate is suitable on its evidence, whoever raised it" % where)

    if listed["Scripted answers"] and meta.get("eval_type") in EVAL_TYPES \
            and meta.get("eval_type") != "workflow-value":
        err.append("Scripted answers: only a workflow-value draft carries them — write `none`")

    if suit.get("phase_b") == "qualifies":
        if meta.get("eval_type") != "workflow-value":
            err.append("Suitability: `phase_b: qualifies` on a draft that is not workflow-value")
        for k in ("known_rework", "accepted_outcome"):
            if norm(retro.get(k, "")) in ("unknown", "none"):
                err.append("Suitability: `phase_b: qualifies` needs observed rework and a "
                           "delivered, accepted outcome — Retrospective `%s` is `%s`"
                           % (k, retro.get(k)))

    boxes = {}
    for line in sections["Status"]:
        m = BOX.match(line)
        if m:
            boxes[norm(m.group(2))] = m.group(1) != " "
    for line in SANITIZATION:
        if norm(line) not in boxes:
            err.append("Status: the sanitization line `- [ ] %s` is missing" % line)
    if status.get("disclosure_approval") == "approved" and not all(
            boxes.get(norm(line)) for line in SANITIZATION):
        err.append("Status: `disclosure_approval: approved` with an unchecked sanitization line")

    seen_text = norm("\n".join("\n".join(sections[s]) for s in SUT_VISIBLE))
    for s in JUDGE:
        values = [v for _, got in listed.get(s, []) for v in got.values()] \
            if s in ITEM_FIELDS else list(flat[s].values())
        for v in values:
            if len(norm(v)) >= MIN_OVERLAP and norm(v) in seen_text:
                warn.append("%s: \"%s…\" also appears word for word in what the SUT sees"
                            % (s, " ".join(v.split())[:60]))

    for n, line in enumerate(text.splitlines(), 1):
        for pattern, what in REFERENCE:
            for m in pattern.finditer(line):
                if what == "a commit-like id" and not (HEX_WORD.search(m.group(0))
                                                       and re.search(r"\d", m.group(0))):
                    continue
                warn.append("line %d: `%s` looks like %s — private references belong in "
                            "the evidence file" % (n, m.group(0), what))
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
