"""The execution history (#479, PR 4): read from what stands sealed, in order.

No model, no network: the runs are the scripted ones of `runs.py`, judged by
`fake_cli/codex` as in `test_judge.py`.

    python3 evals/external/swe-clar-spec/tests/test_history.py
"""

import json
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from runs import CLARIFICATION, CODE  # noqa: E402
from test_judge import RUN_ID, JudgeCase  # noqa: E402

sys.path.insert(0, str(CODE))
import history  # noqa: E402
import ledger  # noqa: E402


class HistoryCase(JudgeCase):
    def out(self):
        """`runs/` and `judgments/` as `--out` has them: the fixtures' own."""
        out = self.tmp / "history-out"
        if not out.exists():
            out.mkdir()
            os.symlink(self.tmp / "out", out / "runs")
            os.symlink(self.tmp / "judgments", out / "judgments")
        return out


class TestRunHistory(HistoryCase):
    def test_a_runs_calls_and_exchanges_are_in_the_order_they_happened(self):
        self.a_run()
        (run,) = history.read(self.out())["runs"]
        self.assertEqual((run["run_id"], run["arm"], run["outcome"]["outcome"]),
                         (RUN_ID, "B", "completed"))  # fmt: skip
        kinds = [(e["kind"], e.get("n") or e.get("question_id")) for e in run["events"]]
        self.assertEqual(
            kinds, [("candidate_call", 1), ("exchange", "B001"), ("candidate_call", 2)]
        )
        first, talk, second = run["events"]
        self.assertIn("Which colour?", first["response"])
        self.assertTrue(first["prompt"].startswith(CLARIFICATION))
        self.assertEqual(talk["asked"], first["response"])
        self.assertEqual(talk["decision"]["final_response"], second["prompt"])
        (attempt,) = talk["attempts"]
        self.assertEqual(attempt["evaluator_only"]["client_draft"], "Blue-ANSWER.")
        self.assertEqual(attempt["client"]["error"], None)
        self.assertIn("usage", attempt["supervisor"])

    def test_a_run_that_is_not_as_it_was_sealed_is_refused(self):
        run_dir = self.a_run()
        (run_dir / "outcome.json").chmod(0o644)
        (run_dir / "outcome.json").write_text("{}")
        with self.assertRaises(ledger.Unreadable):
            history.read(self.out())

    def test_a_judgment_belongs_to_its_run(self):
        run_dir = self.a_run()
        directory = self.judge(run_dir)
        h = history.read(self.out())
        (judgment,) = h["judgments"]
        self.assertEqual(judgment["judgment_id"], directory.name)
        self.assertEqual(h["runs"][0]["judgments"], [directory.name])
        self.assertEqual(judgment["status"], "valid")
        self.assertEqual(sum(judgment["verdicts"].values()), 2)
        self.assertIsNotNone(judgment["evaluator_only"]["prompt"])
        self.assertEqual(history.read(self.out(), run="another")["judgments"], [])

    def test_nothing_is_written_by_reading(self):
        self.a_run()
        out = self.out()
        before = sorted(p for p in self.tmp.rglob("*"))
        json.dumps(history.read(out))
        self.assertEqual(sorted(p for p in self.tmp.rglob("*")), before)


if __name__ == "__main__":
    unittest.main()
