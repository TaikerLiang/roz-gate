#!/usr/bin/env python3
"""The pilot's report (`report.py`, #479 PR 4): Markdown read from what
stands sealed, the same bytes from the same evidence, hidden and visible
units counted apart, nothing written.

    python3 evals/external/swe-clar-spec/tests/test_report.py
"""

import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from runs import CODE, wrote  # noqa: E402
from scripted import LIMITS, answered  # noqa: E402
from test_history import HistoryCase  # noqa: E402
from test_judge import JUDGED, NOTES, NOW, RUN_ID, SPEC, output, unit  # noqa: E402

sys.path.insert(0, str(CODE))
import judge  # noqa: E402
import ledger  # noqa: E402
import report  # noqa: E402

OTHER = "08-TASK-001-B-r1"
SEEN = {"RU-001": "hidden", "RU-002": "visible"}


def visibility(task):
    return SEEN


def section(text, title):
    """A section's lines, blank ones aside."""
    body = text.split("## " + title + "\n\n", 1)[1].split("\n## ", 1)[0]
    return [line for line in body.splitlines() if line]


def build(out, now=NOW):
    return report.build(out, visibility, LIMITS, now)


ONE = (
    "%d run(s) have one. A run's judgments are taken in the order they started"
    " (to the second, then by judgment id)."
)
FIRST = "Verdicts by arm and visibility: each run's valid judgment 1"


class TestReport(HistoryCase):
    def test_a_run_its_dialogue_and_its_judgment_are_reported(self):
        self.judge(self.a_run())
        text = build(self.out())
        (row,) = section(text, "Runs")[2:]
        self.assertEqual(
            row,
            f"| {RUN_ID} | TASK-001 | B | completed |  | 2 | 2 | 1 | client_answer 1 | 0 | 0 | 0 |",
        )
        (judged,) = section(text, "Judgments")[3:]
        self.assertIn("| B | valid | hidden: correct 1; visible: missing 1 |", judged)
        self.assertEqual(
            section(text, FIRST),
            [ONE % 1, section(text, "Judgments")[0],
             "| arm | visibility | correct | partial | incorrect | missing |",
             "|---|---|---|---|---|---|", "| B | hidden | 1 | 0 | 0 | 0 |",
             "| B | visible | 0 | 0 | 0 | 1 |"],
        )  # fmt: skip
        self.assertNotIn("valid judgment 2", text)
        self.assertEqual(section(text, "Outcomes by arm")[2:], ["| B | 1 | completed 1 |"])

    def test_a_violation_says_what_the_run_would_have_ended_as(self):
        self.generate("A", [self.turn("Done.", wrote(), wrote(path="notes/x.md"))], name="a")
        (row,) = section(build(self.out()), "Runs")[2:]
        self.assertIn("| boundary_violation | workspace_changed; ended as completed |", row)
        self.assertTrue(row.endswith("| - | - | - | - | 0 |"))  # no dialogue

    def test_an_invalid_judgment_is_listed_and_not_counted(self):
        run_dir = self.a_run()
        self.judge(run_dir, reply=output(unit("RU-001"), unit("RU-001")))
        text = build(self.out())
        (judged,) = section(text, "Judgments")[3:]
        self.assertIn("| B | invalid | - |", judged)
        self.assertNotIn("## Verdicts by arm", text)

    def test_a_run_judged_twice_counts_once_in_each_ordinals_table(self):
        run_dir = self.a_run()
        clock = iter(datetime(2026, 12, 19, 12, m, tzinfo=timezone.utc) for m in range(10))
        with mock.patch.object(judge, "now", lambda: next(clock)):
            # the second judgment's random id may sort before the first's
            self.judge(run_dir, reply=output(unit("RU-001", "missing"), unit("RU-002", "missing")))
            self.judge(run_dir)
        done = self.turn("That is all.\nCLARIFICATION FINISHED", wrote(SPEC),
                         wrote(NOTES, "specification/a/notes.md"))  # fmt: skip
        calls = [self.turn("Which colour?"), done]
        _, other, _ = self.generate("B", calls, answered("Blue."), name="other", run_id=OTHER)
        self.judge(other)
        text = build(self.out())
        self.assertEqual(len(section(text, "Judgments")[3:]), 3)
        first = section(text, FIRST)
        self.assertEqual(first[0], ONE % 2)
        self.assertEqual(
            first[4:], ["| B | hidden | 1 | 0 | 0 | 1 |", "| B | visible | 0 | 0 | 0 | 2 |"]
        )
        second = section(text, "Verdicts by arm and visibility: each run's valid judgment 2")
        self.assertEqual(second[0], ONE % 1)
        self.assertEqual(
            second[4:], ["| B | hidden | 1 | 0 | 0 | 0 |", "| B | visible | 0 | 0 | 0 | 1 |"]
        )

    def test_the_ledger_and_each_calls_usage_are_shown_and_nothing_unobserved_is_zero(self):
        self.judge(self.a_run())
        text = build(self.out())
        ledger_rows = section(text, "Ledger")[2:]
        self.assertIn("| pilot_candidate_calls | 2 | unset | 0 | no |", ledger_rows)
        self.assertIn("| pilot_judgments | 1 | unset | 0 | no |", ledger_rows)
        self.assertIn("| pilot_candidate_cost_usd | 0 | unset | 2 | no |", ledger_rows)
        usage = section(text, "Usage per call")[2:]
        self.assertEqual([row.split(" | ")[1] for row in usage],
                         ["candidate", "candidate", "client", "supervisor", "judge"])  # fmt: skip
        candidate, client = usage[0].split(" | "), usage[2].split(" | ")
        self.assertEqual(candidate[4:6], ["unobserved (unavailable)", "unobserved (unavailable)"])
        self.assertEqual(client[4:6], ["11 (measured)", "22 (measured)"])
        self.assertTrue(candidate[3].endswith("(measured)"))

    def test_a_partial_figure_is_unobserved_with_its_lower_bound(self):
        row = {"usage": {"input_tokens": {"value": 7, "class": "partial"}}}
        get = report.FIGURES[1][1]
        self.assertEqual(report.figure(row, get), "unobserved (partial, at least 7)")
        self.assertEqual(report.figure({"usage": {}}, get), "unobserved (not reported)")

    def test_the_report_ends_with_what_it_is_and_is_not(self):
        text = build(self.out())
        self.assertTrue(text.endswith("## What this is\n\n" + report.CLOSING + "\n"))
        for said in ("three tasks", "k = 1", "no aggregate score", "no claim"):
            self.assertIn(said, report.CLOSING)

    def test_the_same_evidence_gives_the_same_bytes_and_nothing_is_written(self):
        self.judge(self.a_run())
        out = self.out()
        before = sorted(self.tmp.rglob("*"))
        first = build(out)
        self.assertEqual(build(out), first)
        self.assertEqual(sorted(self.tmp.rglob("*")), before)

    def test_a_run_that_is_not_as_it_was_sealed_is_refused(self):
        run_dir = self.a_run()
        os.chmod(run_dir / "outcome.json", 0o644)
        (run_dir / "outcome.json").write_text("{}")
        with self.assertRaises(ledger.Unreadable):
            build(self.out())

    def test_each_judgment_states_its_conditions(self):
        self.judge(self.a_run())
        text = build(self.out())
        head, _, (row,) = section(text, "Judgments")[0], None, section(text, "Judgments")[3:]
        self.assertEqual(
            head,
            "Conditions: rubric_version v0, judge_model %s, protocol_digest %s, runtime_digest "
            "%s." % (NOW["judge_model"], NOW["protocol_digest"], NOW["runtime_digest"]),
        )
        self.assertTrue(row.endswith(
            "| v0 | %s | %s | %s |" % (NOW["judge_model"], "p" * 64, "r" * 64)
        ))  # fmt: skip
        self.assertEqual(section(text, FIRST)[1], head)
        self.assertEqual(section(text, report.EXPLORATORY), ["None."])

    def test_a_judgment_under_other_conditions_is_exploratory_and_in_no_tally(self):
        run_dir = self.a_run()
        self.judge(run_dir)
        for k, other in (("rubric_version", "v9"), ("judge_model", "another"),
                         ("protocol_digest", "x"), ("runtime_digest", "y")):  # fmt: skip
            with self.subTest(k):
                text = build(self.out(), {**NOW, k: other})
                self.assertEqual(section(text, "Judgments")[1:], ["None."])
                (row,) = section(text, report.EXPLORATORY)[2:]
                self.assertIn(f"| {RUN_ID} | B | valid |", row)
                self.assertNotIn("## Verdicts by arm", text)
        # with no approval nothing is current: every judgment is exploratory,
        # one that records no digest too
        unknown = {"conditions": {k: None for k in report.CONDITIONS}}
        self.assertFalse(report.current(unknown, {k: None for k in report.CONDITIONS}))
        text = build(self.out(), {**NOW, "protocol_digest": None, "runtime_digest": None})
        self.assertEqual(len(section(text, report.EXPLORATORY)[2:]), 1)
        self.assertNotIn("## Verdicts by arm", text)
        # judged again under the current conditions: only that one is counted
        self.judge(run_dir, meta={**JUDGED, "runtime_digest": "z" * 64})
        text = build(self.out())
        self.assertEqual(len(section(text, "Judgments")[3:]), 1)
        self.assertEqual(len(section(text, report.EXPLORATORY)[2:]), 1)
        self.assertEqual(section(text, FIRST)[0], ONE % 1)
        self.assertNotIn("valid judgment 2", text)

    def test_a_cell_cannot_break_the_table(self):
        self.assertEqual(report.cell("a|b\nc"), "a\\|b c")


if __name__ == "__main__":
    unittest.main()
