#!/usr/bin/env python3
"""The pilot's report (`report.py`, #479 PR 4): Markdown read from what
stands sealed, the same bytes from the same evidence, hidden and visible
units counted apart, nothing written.

    python3 evals/external/swe-clar-spec/tests/test_report.py
"""

import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from runs import CODE, wrote  # noqa: E402
from test_history import HistoryCase  # noqa: E402
from test_judge import RUN_ID, output, unit  # noqa: E402

sys.path.insert(0, str(CODE))
import ledger  # noqa: E402
import report  # noqa: E402

SEEN = {"RU-001": "hidden", "RU-002": "visible"}


def visibility(task):
    return SEEN


def section(text, title):
    return text.split("## " + title + "\n\n", 1)[1].split("\n\n", 1)[0].splitlines()


class TestReport(HistoryCase):
    def test_a_run_its_dialogue_and_its_judgment_are_reported(self):
        self.judge(self.a_run())
        text = report.build(self.out(), visibility)
        (row,) = section(text, "Runs")[2:]
        self.assertEqual(
            row,
            f"| {RUN_ID} | TASK-001 | B | completed |  | 2 | 2 | 1 | client_answer 1 | 0 | 0 | 0 |",
        )
        (judged,) = section(text, "Judgments")[2:]
        self.assertTrue(judged.endswith("| B | valid | hidden: correct 1; visible: missing 1 |"))
        self.assertEqual(
            section(text, "Verdicts by arm and visibility (valid judgments)")[2:],
            ["| B | hidden | 1 | 0 | 0 | 0 |", "| B | visible | 0 | 0 | 0 | 1 |"],
        )
        self.assertEqual(section(text, "Outcomes by arm")[2:], ["| B | 1 | completed 1 |"])

    def test_a_violation_says_what_the_run_would_have_ended_as(self):
        self.generate("A", [self.turn("Done.", wrote(), wrote(path="notes/x.md"))], name="a")
        (row,) = section(report.build(self.out(), visibility), "Runs")[2:]
        self.assertIn("| boundary_violation | workspace_changed; ended as completed |", row)
        self.assertTrue(row.endswith("| - | - | - | - | 0 |"))  # no dialogue

    def test_an_invalid_judgment_is_listed_and_not_counted(self):
        run_dir = self.a_run()
        self.judge(run_dir, reply=output(unit("RU-001"), unit("RU-001")))
        text = report.build(self.out(), visibility)
        (judged,) = section(text, "Judgments")[2:]
        self.assertTrue(judged.endswith("| B | invalid | - |"))
        self.assertEqual(section(text, "Verdicts by arm and visibility (valid judgments)")[2:], [])

    def test_the_same_evidence_gives_the_same_bytes_and_nothing_is_written(self):
        self.judge(self.a_run())
        out = self.out()
        before = sorted(self.tmp.rglob("*"))
        first = report.build(out, visibility)
        self.assertEqual(report.build(out, visibility), first)
        self.assertEqual(sorted(self.tmp.rglob("*")), before)

    def test_a_run_that_is_not_as_it_was_sealed_is_refused(self):
        run_dir = self.a_run()
        os.chmod(run_dir / "outcome.json", 0o644)
        (run_dir / "outcome.json").write_text("{}")
        with self.assertRaises(ledger.Unreadable):
            report.build(self.out(), visibility)

    def test_a_cell_cannot_break_the_table(self):
        self.assertEqual(report.cell("a|b\nc"), "a\\|b c")


if __name__ == "__main__":
    unittest.main()
