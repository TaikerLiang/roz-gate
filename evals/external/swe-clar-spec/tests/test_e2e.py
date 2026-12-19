#!/usr/bin/env python3
"""End to end on scripted CLIs (#479 PR 4): the four arms of one task run
through `arms.run` (arm C on #439's forge with the trusted holder, B and C
with the Client/Supervisor dialogue), each completed run judged, and then
everything read back as the ledger, the execution history, the Langfuse
payload files and the report, which must agree with one another. No model,
no container, no network but the forge on 127.0.0.1.

    python3 evals/external/swe-clar-spec/tests/test_e2e.py
"""

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from runs import CODE, wrote  # noqa: E402
from scripted import LIMITS, answered  # noqa: E402
from test_arms import DONE, SUMMARY, spec  # noqa: E402
from test_history import HistoryCase  # noqa: E402
from test_judge import output, unit  # noqa: E402

sys.path.insert(0, str(CODE))
import bundle  # noqa: E402
import history  # noqa: E402
import langfuse_payloads  # noqa: E402
import ledger  # noqa: E402
import report  # noqa: E402

IDS = {arm: "0%d-TASK-001-%s-r1" % (n, arm) for n, arm in enumerate("ABCO", 1)}
REPLY = output(
    unit("RU-001", doc="doc-01.md", excerpt="Boxes are stacked by colour."),
    unit("RU-002", "missing"),
)


class TestEndToEnd(HistoryCase):
    def run_all(self):
        made = {}
        for arm, calls, replies in (
            ("A", [self.turn("Done.", wrote())], ()),
            ("B", [self.turn("Which colour?"), self.turn(DONE, wrote())], answered("Blue.")),
            ("C", [self.turn("Pass done.", {"sh": SUMMARY}), self.turn("Pass done.", spec())], ()),
            ("O", [self.turn("Done.", wrote())], ()),
        ):
            out, run_dir, _ = self.generate(arm, calls, replies, name=IDS[arm], run_id=IDS[arm])
            self.assertEqual(out["outcome"], "completed", (arm, out))
            made[arm] = run_dir
        judged = {arm: self.judge(run_dir, reply=REPLY) for arm, run_dir in made.items()}
        return made, judged

    def test_four_arms_run_judged_and_read_back_consistently(self):
        made, judged = self.run_all()
        for directory in [*made.values(), *judged.values()]:
            self.assertEqual(bundle.verify(directory), [], directory)

        h = history.read(self.out())
        self.assertEqual([r["run_id"] for r in h["runs"]], list(IDS.values()))
        self.assertEqual([r["judgments"] for r in h["runs"]],
                         [[judged[a].name] for a in "ABCO"])  # fmt: skip
        self.assertEqual({j["status"] for j in h["judgments"]}, {"valid"})
        calls = {r["arm"]: [e for e in r["events"] if e["kind"] == "candidate_call"]
                 for r in h["runs"]}  # fmt: skip
        self.assertEqual({a: len(c) for a, c in calls.items()}, {"A": 1, "B": 2, "C": 2, "O": 1})
        talk = [e for r in h["runs"] for e in r["events"] if e["kind"] == "exchange"]
        self.assertEqual([e["question_id"] for e in talk], ["B001"])

        table = ledger.tally(ledger.calls(self.out()), LIMITS)
        evaluator = sum(
            len([k for k in ("client", "supervisor") if k in a])
            for r in h["runs"] for e in r["events"] if e["kind"].endswith("exchange")
            for a in e["attempts"]
        )  # fmt: skip
        self.assertEqual(table["pilot_candidate_calls"]["used"], 6)
        self.assertEqual(table["pilot_evaluator_calls"]["used"], evaluator)
        self.assertEqual(table["pilot_judgments"]["used"], 4)

        index = langfuse_payloads.write(self.out(), self.tmp / "payloads")
        self.assertEqual([(e["kind"], e["id"]) for e in index],
                         [("run", i) for i in IDS.values()]
                         + [("judgment", d.name) for d in sorted(judged.values())])  # fmt: skip
        sent = "".join((self.tmp / "payloads" / e["file"]).read_text() for e in index)
        for directory in judged.values():
            prompt = (directory / "record" / "prompt.txt").read_text()
            self.assertNotIn(json.dumps(prompt)[1:200], sent)

        text = report.build(self.out(), lambda task: {"RU-001": "hidden", "RU-002": "visible"},
                            LIMITS)  # fmt: skip
        runs = text.split("## Runs\n\n", 1)[1].split("\n\n", 1)[0].splitlines()[2:]
        self.assertEqual([row.split(" | ")[2:4] for row in runs],
                         [[a, "completed"] for a in "ABCO"])  # fmt: skip
        self.assertIn("4 run(s) have one.", text)
        for arm in "ABCO":
            self.assertIn("| %s | hidden | 1 | 0 | 0 | 0 |" % arm, text)
            self.assertIn("| %s | visible | 0 | 0 | 0 | 1 |" % arm, text)
        self.assertIn("| pilot_judgments | 4 |", text)
        self.assertTrue(text.endswith(report.CLOSING + "\n"))


if __name__ == "__main__":
    unittest.main()
