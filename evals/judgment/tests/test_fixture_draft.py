#!/usr/bin/env python3
"""Unit tests for the fixture-draft checker (#434) — no model. Run directly,
or by lint J4 on every push.

    python3 evals/judgment/tests/test_fixture_draft.py

Each error the checker names is proved by one mutation of a draft that
passes; each warning is proved to be a warning (exit 0).
"""

import os
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
SKILL = os.path.join(ROOT, "skills", "eval-fixture")
EXAMPLES = ("expiry-unit", "guard-in-worktree", "ci-gate-errors")


def load():
    path = os.path.join(SKILL, "check_draft.py")
    spec = spec_from_loader("check_draft", SourceFileLoader("check_draft", path))
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def example(name, suffix=".md"):
    with open(os.path.join(SKILL, "examples", name + suffix), encoding="utf-8") as f:
        return f.read()


def run():
    """[(name, ok)] — every check, so the caller prints them all."""
    out = []

    def check(name, ok):
        out.append((name, bool(ok)))

    try:
        cd = load()
    except (OSError, ImportError, SyntaxError):
        return [("check_draft loads", False)]

    drafts = {}
    for name in EXAMPLES:
        try:
            drafts[name] = example(name)
        except OSError:
            check("example %s exists" % name, False)
            continue
        err, warn = cd.check(drafts[name])
        check("example %s: no error (%s)" % (name, "; ".join(err)), not err)
        check("example %s: no warning (%s)" % (name, "; ".join(warn)), not warn)
        check("example %s: its evidence companion exists" % name,
              os.path.exists(os.path.join(SKILL, "examples", name + ".evidence.md")))
        check("example %s: both approvals are pending and no box is checked" % name,
              "- gold_approval: pending" in drafts[name]
              and "- disclosure_approval: pending" in drafts[name]
              and "- [x]" not in drafts[name].lower())
    if len(drafts) != len(EXAMPLES):
        return out
    judgment, value, thin = (drafts[n] for n in EXAMPLES)

    def errors(text, needle):
        err, _ = cd.check(text)
        return any(needle in e for e in err)

    def mutated(name, text, old, new, needle):
        check("mutation — %s: the source holds the literal" % name, old in text)
        check("mutation — %s: red" % name, errors(text.replace(old, new, 1), needle))

    # --- the skeleton
    mutated("a section removed", value, "## Retrospective\n", "", "is missing")
    mutated("a section the format does not have", value,
            "## Suitability\n", "## Suitability and notes\n", "is not part of the format")
    # --- Codex, PR #436 round 2: a finding prints only names the format defines
    secret = "https://forge.internal.example/private-project"

    def silent(text):
        err, warn = cd.check(text)
        return bool(err) and not any(secret in x or "private-project" in x for x in err + warn)

    check("no echo — an unknown section heading is reported by its line",
          silent(judgment.replace("## Suitability\n", "## %s\n" % secret, 1)))
    check("no echo — an unknown heading beside a complete skeleton",
          silent(judgment.replace("## Status\n", "## %s\nx\n\n## Status\n" % secret, 1)))
    check("no echo — an item id that is not `G1`-shaped is reported by its line",
          silent(value.replace("### G2\n", "### %s\n" % secret, 1))
          and errors(value.replace("### G2\n", "### %s\n" % secret, 1),
                     "an item id is a few capitals and a number"))
    check("no echo — a malformed item's own field errors do not name it",
          silent(value.replace("### G2\n- kind: important\n",
                               "### private-project\n- kind: nonsense\n", 1)))
    _field = value.replace("- cutoff: the issue asking",
                           "- privateproject_owner: x\n- cutoff: the issue asking", 1)
    check("no echo — an unknown field name is not repeated",
          cd.check(_field)[0] and not any("privateproject" in e for e in cd.check(_field)[0]))
    check("no echo — a task-input heading is never a finding at all",
          cd.check(judgment.replace("````\nYou are the tester",
                                    "````\n## %s\nYou are the tester" % secret, 1))[0] == [])
    _a, _b = thin.index("## Scripted answers"), thin.index("## Oracle and reconstruction")
    _c = thin.index("## Suitability")
    check("mutation — two sections in the wrong order: red",
          errors(thin[:_a] + thin[_b:_c] + thin[_a:_b] + thin[_c:], "out of order"))
    check("mutation — a section written twice: red",
          errors(thin + "\n## Status\n- gold_approval: pending\n", "appears twice"))
    mutated("text before the first section", thin, "# Eval fixture draft: ci-gate-errors\n",
            "# Eval fixture draft: ci-gate-errors\nA note to the reviewer.\n",
            "before the first section")

    # --- fields and vocabularies
    mutated("an empty field", value, "- value_shape: a finding nobody raised — an existing "
            "safeguard silently stops applying", "- value_shape:", "`value_shape` is missing")
    mutated("an eval type outside the three", value, "- eval_type: workflow-value",
            "- eval_type: benchmark", "`eval_type` holds a value outside its vocabulary")
    mutated("a candidate with no discovery source", value,
            "- discovery_source: code-review\n- validation_evidence: observed-defect",
            "- validation_evidence: observed-defect", "`discovery_source` is missing")
    mutated("a candidate with no validation evidence", value,
            "- validation_evidence: observed-defect\n", "", "`validation_evidence` is missing")
    mutated("an origin offered as the evidence", value,
            "- validation_evidence: observed-defect", "- validation_evidence: human",
            "`validation_evidence` holds a value outside its vocabulary")
    mutated("suitable on unknown evidence", thin,
            "- discovery_source: human\n- validation_evidence: unknown\n"
            "- comparison_gold: unsuitable",
            "- discovery_source: human\n- validation_evidence: unknown\n"
            "- comparison_gold: suitable", "suitable on its evidence")
    mutated("an approval removed", value, "- disclosure_approval: pending\n", "",
            "`disclosure_approval` is missing")
    mutated("an approval outside the vocabulary", value, "- gold_approval: pending",
            "- gold_approval: yes", "`gold_approval` holds a value outside its vocabulary")
    mutated("a sanitization line removed", value, "- [ ] no customer data\n", "",
            "sanitization line")
    mutated("disclosure approved with an unchecked box", value,
            "- disclosure_approval: pending", "- disclosure_approval: approved",
            "unchecked sanitization line")
    mutated("scripted answers on a judgment draft", judgment,
            "## Scripted answers\nnone",
            "## Scripted answers\n### A1\n- question: q\n- answer: a\n- grounded_in: g",
            "only a workflow-value draft")
    mutated("a measured fact that lives in the task input", value,
            "- lives_in: the guard script — the call that reads the branch takes no path\n"
            "  argument", "- lives_in: the task input", "never in the task input")
    mutated("a measured fact with no location", value,
            "- lives_in: the guard's test helper", "- lives_in: unknown",
            "never in the task input")
    check("mutation — no gold candidate: red",
          errors(thin[:thin.index("### G1")] + "none\n\n"
                 + thin[thin.index("## Retrospective"):], "nothing to judge"))
    mutated("a duplicate item id", value, "### G2\n", "### G1\n", "the id is used twice")

    # --- review B1: nothing is decided by which copy comes last
    mutated("an approval written twice, approved then pending", value,
            "- gold_approval: pending\n", "- gold_approval: approved\n- gold_approval: pending\n",
            "`gold_approval` appears twice")
    mutated("validation evidence written twice", value,
            "- validation_evidence: observed-defect\n",
            "- validation_evidence: unknown\n- validation_evidence: observed-defect\n",
            "`validation_evidence` appears twice")
    mutated("a field written twice with the same value", value,
            "- eval_type: workflow-value\n",
            "- eval_type: workflow-value\n- eval_type: workflow-value\n",
            "`eval_type` appears twice")
    mutated("a checklist line written twice", value, "- [ ] no credentials\n",
            "- [ ] no credentials\n- [x] no credentials\n", "checklist line appears twice")
    mutated("a checklist line written twice, both unchecked", value, "- [ ] no credentials\n",
            "- [ ] no credentials\n- [ ] no credentials\n", "checklist line appears twice")

    # --- review B2: every nonblank line is read
    mutated("orphan text before the first item", value, "## Gold candidates\n### G1\n",
            "## Gold candidates\nThe fix was to judge the file's worktree.\n### G1\n",
            "content before the first `### <id>` item")
    mutated("a sentence inside an item", value, "- uncertainty: none\n- discovery_source: "
            "code-review\n- validation_evidence: observed-defect",
            "- uncertainty: none\nThe guard reads the wrong directory.\n- discovery_source: "
            "code-review\n- validation_evidence: observed-defect",
            "not a field, a continuation")
    mutated("an unknown field inside an item", value, "- kind: important\n- statement: once",
            "- kind: important\n- answer_key: judge the worktree\n- statement: once",
            "a field this section does not have")
    mutated("a sentence in a flat section", value, "## Retrospective\n",
            "## Retrospective\nSee the release note.\n", "not a field, a continuation")
    mutated("an unknown field in a flat section", value, "- cutoff: the issue asking",
            "- reviewer: someone\n- cutoff: the issue asking",
            "a field this section does not have")
    mutated("a checklist line the format does not list", value, "- [ ] no credentials\n",
            "- [ ] no credentials\n- [x] reviewed by legal\n",
            "not in the format's list")
    mutated("a fenced block in a structured section", value, "## Retrospective\n",
            "## Retrospective\n```\nthe answer\n```\n", "a fenced block is not part of")
    mutated("an item heading in a flat section", value, "## Retrospective\n",
            "## Retrospective\n### R1\n", "not a field, a continuation")
    mutated("`none` beside an item", value, "## Gold candidates\n### G1\n",
            "## Gold candidates\nnone\n### G1\n", "content before the first")

    # --- the task input is literal (Codex, PR #436)
    def task_with(text, body):
        a = text.index("## Intake: task input\n") + len("## Intake: task input\n")
        return text[:a] + body + text[text.index("\n## Intake: discoverable facts"):]

    literal = ("````\n## Request\nDo it.\n\n### Notes\n- eval_type: benchmark\n"
               "```sh\nmake\n```\n````\n")
    err, warn = cd.check(task_with(thin, literal))
    check("task input: its own headings, fields and code fence are content (%s)"
          % "; ".join(err), not err)
    check("mutation — task text outside the fenced block: red",
          errors(task_with(thin, "Do it.\n````\nmore\n````\n"), "outside the fenced block"))
    check("mutation — task input with no fenced block: red",
          errors(task_with(thin, "Do it.\n"), "expected exactly one"))
    check("mutation — two fenced blocks in the task input: red",
          errors(task_with(thin, "````\na\n````\n````\nb\n````\n"), "expected exactly one"))
    check("mutation — an empty task input: red",
          errors(task_with(thin, "````\n````\n"), "is empty"))
    check("mutation — a fence that never closes: red",
          errors(task_with(thin, "````\nDo it.\n"), "never closed"))

    # --- review S1: Phase B needs a human a script can replay
    phase_b = value.replace("- phase_b: does-not-qualify", "- phase_b: qualifies", 1).replace(
        "- human_protocol: not-reproducible", "- human_protocol: reproducible", 1)
    check("phase B: observed rework, a delivered outcome and a reproducible human qualify (%s)"
          % "; ".join(cd.check(phase_b)[0]), not cd.check(phase_b)[0])
    mutated("phase B on an unsolicited correction", phase_b,
            "- human_protocol: reproducible", "- human_protocol: not-reproducible",
            "cannot replay a correction nobody asked for")
    mutated("phase B on unknown rework", phase_b,
            "- known_rework: the guard was rewritten to judge the worktree that holds the\n"
            "  file being written, a test in the automation's real shape was added, and\n"
            "  an invalid branch template was made to refuse writes instead of disabling\n"
            "  the guard", "- known_rework: unknown", "needs observed rework")
    mutated("phase B on a judgment draft", judgment, "- phase_b: does-not-qualify",
            "- phase_b: qualifies", "not workflow-value")
    mutated("no human-protocol judgment", value, "- human_protocol: not-reproducible\n", "",
            "`human_protocol` is missing")
    mutated("no human-protocol reason", value,
            value[value.index("- human_protocol_reason:"):value.index("\n## Status")],
            "- human_protocol_reason:", "`human_protocol_reason` is missing")
    check("phase B: an empty scripted-answer list does not disqualify by itself",
          not cd.check(phase_b[:phase_b.index("### A1")] + "none\n\n"
                       + phase_b[phase_b.index("## Oracle and reconstruction"):])[0])

    # --- warnings: exit 0, and never the value itself
    def warns(text, needle):
        err, warn = cd.check(text)
        return not err and any(needle in w for w in warn)

    leak = cd.read_fields(cd.split(value, [])[1]["Retrospective"],
                          cd.FIELDS["Retrospective"], "Retrospective", [])["known_rework"]
    leaked = value.replace("and leaves the user's checkout\nalone.",
                           "and leaves the user's checkout\nalone. " + leak, 1)
    check("warning — judge material repeated in the task input is a warning, never an error",
          warns(leaked, "`known_rework` also appears word for word"))
    check("warning — the overlap warning names the field and does not repeat its text",
          not any(leak[:30] in w for w in cd.check(leaked)[1]))
    check("warning — a measured fact stated in the task input",
          warns(value.replace(
              "alone.\n", "alone. That guard decides which branch is current by asking git "
              "in the process's working directory, not in the directory of the file being "
              "written.\n", 1), "discovering it is what the eval measures"))
    check("warning — a short shared value is not reported",
          cd.check(judgment.replace("## Intake: pre-cutoff discussion\nnone",
                                    "## Intake: pre-cutoff discussion\n### H1\n"
                                    "- exposed_as: issue comment\n- text: none", 1)) == ([], []))
    for what, secret in (("a URL", "https://forge.internal.example/x/1"),
                         ("an issue or CR number", "#1234"),
                         ("a commit-like id", "3f2a9c1"),
                         ("an e-mail address", "pat@corp.example")):
        hit = thin.replace("- cutoff: the request is filed",
                           "- cutoff: see %s; the request is filed" % secret, 1)
        check("warning — %s is flagged by line and kind" % what, warns(hit, what))
        check("warning — %s: the matched value is not repeated" % what,
              not any(secret in w for w in cd.check(hit)[1]))
    check("warning — an ordinary word made of hex letters is not a commit id",
          not any("commit-like" in w for w in cd.check(
              thin.replace("- cutoff: the request", "- cutoff: a decade ago, the request", 1))[1]))

    # --- review S2: an approved review is not usable gold
    approved = thin.replace("- gold_approval: pending", "- gold_approval: approved", 1)
    check("warning — approved with no suitable candidate: a warning, exit 0",
          warns(approved, "nothing here is usable gold"))
    check("an approved draft with a suitable candidate carries no such warning",
          not any("usable gold" in w for w in cd.check(
              value.replace("- gold_approval: pending", "- gold_approval: approved", 1))[1]))
    check("the checker says what a pass is not",
          "semantic leak" in (cd.__doc__ or "") and "never a value" in (cd.__doc__ or ""))
    return out


if __name__ == "__main__":
    results = run()
    for name, ok in results:
        print("%s %s" % ("PASS" if ok else "FAIL", name))
    bad = sum(1 for _, ok in results if not ok)
    print("\n%d passed, %d failed" % (len(results) - bad, bad))
    sys.exit(1 if bad else 0)
