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

    mutated("a section removed", value, "## Retrospective\n", "", "is missing")
    mutated("a section the format does not have", value,
            "## Suitability\n", "## Suitability and notes\n", "is not part of the format")
    _a, _b = thin.index("## Scripted answers"), thin.index("## Oracle and reconstruction")
    _c = thin.index("## Suitability")
    check("mutation — two sections in the wrong order: red",
          errors(thin[:_a] + thin[_b:_c] + thin[_a:_b] + thin[_c:], "out of order"))
    mutated("an empty field", value, "- value_shape: a finding nobody raised",
            "- value_shape:\n- x_was: a finding nobody raised", "`value_shape` is missing")
    mutated("an eval type outside the three", value, "- eval_type: workflow-value",
            "- eval_type: benchmark", "expected one of judgment")
    mutated("a candidate with no discovery source", value,
            "- discovery_source: code-review\n- validation_evidence: observed-defect",
            "- validation_evidence: observed-defect", "`discovery_source` is missing")
    mutated("a candidate with no validation evidence", value,
            "- validation_evidence: observed-defect\n", "", "`validation_evidence` is missing")
    mutated("an origin offered as the evidence", value,
            "- validation_evidence: observed-defect", "- validation_evidence: human",
            "expected one of repository-fact")
    mutated("suitable on unknown evidence", thin,
            "- discovery_source: human\n- validation_evidence: unknown\n"
            "- comparison_gold: unsuitable",
            "- discovery_source: human\n- validation_evidence: unknown\n"
            "- comparison_gold: suitable", "suitable on its evidence")
    mutated("an approval removed", value, "- disclosure_approval: pending\n", "",
            "`disclosure_approval` is missing")
    mutated("an approval outside the vocabulary", value, "- gold_approval: pending",
            "- gold_approval: yes", "expected one of pending")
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
    mutated("phase B on unknown rework", value,
            "- known_rework: the guard was rewritten", "- known_rework: unknown\n- x_was: the",
            "needs observed rework")
    mutated("phase B on a judgment draft", judgment, "- phase_b: does-not-qualify",
            "- phase_b: qualifies", "not workflow-value")
    check("mutation — no gold candidate: red",
          errors(thin[:thin.index("### G1")] + "none\n\n"
                 + thin[thin.index("## Retrospective"):], "nothing to judge"))
    check("mutation — an empty task input: red",
          errors(thin[:thin.index("The automation opens")] + "\n"
                 + thin[thin.index("## Intake: discoverable"):], "task input is empty"))
    mutated("a duplicate item id", value, "### G2\n", "### G1\n", "the id is used twice")

    def warns(text, needle):
        err, warn = cd.check(text)
        return not err and any(needle in w for w in warn)

    _sections = cd.parse(value)[0]
    leak = cd.fields(_sections["Retrospective"])["known_rework"]
    check("warning — judge material repeated in the task input is a warning, never an error",
          warns(value.replace("and leaves the user's checkout\nalone.",
                              "and leaves the user's checkout\nalone. " + leak, 1),
                "also appears word for word"))
    check("warning — a measured fact stated in the task input",
          warns(value.replace(
              "alone.\n", "alone. That guard decides which branch is current by asking git "
              "in the process's working directory, not in the directory of the file being "
              "written.\n", 1), "discovering it is what the eval measures"))
    check("warning — a short shared value is not reported",
          cd.check(judgment.replace("## Intake: pre-cutoff discussion\nnone",
                                    "## Intake: pre-cutoff discussion\n### H1\n"
                                    "- exposed_as: issue comment\n- text: none", 1))[1] == [])
    for needle, text in (("a URL", "see https://forge.example/x"),
                         ("an issue or CR number", "as decided in #1234"),
                         ("a commit-like id", "fixed by 3f2a9c1"),
                         ("an e-mail address", "ask pat@example.org")):
        check("warning — %s is flagged" % needle,
              warns(thin.replace("- cutoff: the request is filed",
                                 "- cutoff: %s; the request is filed" % text, 1), needle))
    check("warning — an ordinary word made of hex letters is not a commit id",
          not any("commit-like" in w for w in cd.check(
              thin.replace("- cutoff: the request", "- cutoff: a decade ago, the request", 1))[1]))
    check("the checker says what a pass is not",
          "not" in (cd.__doc__ or "") and "semantic leak" in (cd.__doc__ or ""))
    return out


if __name__ == "__main__":
    results = run()
    for name, ok in results:
        print("%s %s" % ("PASS" if ok else "FAIL", name))
    bad = sum(1 for _, ok in results if not ok)
    print("\n%d passed, %d failed" % (len(results) - bad, bad))
    sys.exit(1 if bad else 0)
