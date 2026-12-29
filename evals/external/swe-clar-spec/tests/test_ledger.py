#!/usr/bin/env python3
"""The pilot's ledger and its aggregate limits (#479).

    python3 tests/test_ledger.py

No model, no network, no container: the runs and judgments are invented
directories, sealed as a real one is.
"""

import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

CODE = Path(os.environ.get("SPEC_EVAL_DIR") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(CODE))
import bundle  # noqa: E402
import ledger  # noqa: E402

LIMITS = {
    "run_wall_seconds": 600,
    "client_questions_per_run": 5,
    "supervisor_revisions_per_reply": 2,
    "arm_b_turns_per_run": 6,
    "arm_c_rounds_per_run": 8,
    "judgment_timeout_seconds": 300,
    "pilot_candidate_calls": 40,
    "pilot_evaluator_calls": 200,
    "pilot_judgments": 24,
    "pilot_wall_seconds": 9000,
    "pilot_candidate_cost_usd": 50,
    "pilot_evaluator_tokens": 1000000,
}


def figure(value, cls="measured"):
    return {"value": value, "class": cls}


NONE = figure(None, "unavailable")


def call(role, wall=10.0, cost=NONE, tokens=(NONE, NONE), n=1):
    return {
        "role": role,
        "call": n,
        "usage": {
            "cost_usd_estimate": cost,
            "input_tokens": tokens[0],
            "output_tokens": tokens[1],
        },
        "timing": {"wall_seconds": figure(wall)},
    }


def candidate(cost=1.5, cls="derived", **kw):
    return call("candidate", cost=figure(cost, cls), **kw)


def evaluator(role="client", tokens=(100, 20), cls="measured", **kw):
    return call(role, tokens=(figure(tokens[0], cls), figure(tokens[1], cls)), **kw)


class Case(unittest.TestCase):
    def setUp(self):
        self.out = Path(tempfile.mkdtemp(prefix="spec-eval-ledger-"))

    def run_of(self, name, *calls, seal=True):
        directory = self.out / "runs" / name
        directory.mkdir(parents=True)
        (directory / "usage.json").write_text(json.dumps(list(calls)))
        if seal:
            bundle.seal(directory)
        return directory

    def judgment(self, name, wall=30.0, tokens=(500, 50), cls="measured"):
        directory = self.out / "judgments" / name
        (directory / "record").mkdir(parents=True)
        usage = evaluator("judge", tokens, cls, wall=wall)
        record = {"usage": usage["usage"], "timing": usage["timing"], "status": "valid"}
        (directory / "record" / "manifest.json").write_text(json.dumps(record))
        bundle.seal(directory)

    def table(self, **limits):
        return ledger.tally(ledger.calls(self.out), {**LIMITS, **limits})

    def refusal(self, what, **limits):
        return ledger.refusal(self.table(**limits), what, {**LIMITS, **limits})


class TestCalls(Case):
    def test_every_call_on_record_is_read_with_where_it_was_made(self):
        self.run_of("02-T-B-r1", candidate(), evaluator(), evaluator("supervisor"))
        self.run_of("01-T-A-r1", candidate())
        self.judgment("J-1")
        self.assertEqual(
            [(r["where"], r["role"]) for r in ledger.calls(self.out)],
            [
                ("01-T-A-r1", "candidate"),
                ("02-T-B-r1", "candidate"),
                ("02-T-B-r1", "client"),
                ("02-T-B-r1", "supervisor"),
                ("J-1", "judge"),
            ],
        )

    def test_nothing_on_record_is_an_empty_ledger(self):
        self.assertEqual(ledger.calls(self.out), [])
        self.assertEqual({r["used"] for r in self.table().values()}, {0})

    def test_a_directory_that_is_not_sealed_is_not_skipped(self):
        self.run_of("01-T-A-r1", candidate())
        self.run_of("02-T-B-r1", candidate(), seal=False)
        with self.assertRaisesRegex(ledger.Unreadable, "runs/02-T-B-r1: not sealed"):
            ledger.calls(self.out)

    def test_a_run_changed_after_its_seal_is_not_counted_as_recorded(self):
        directory = self.run_of("01-T-A-r1", candidate(), candidate(n=2))
        os.chmod(directory / "usage.json", 0o644)
        (directory / "usage.json").write_text(json.dumps([candidate()]))
        with self.assertRaisesRegex(ledger.Unreadable, "usage.json: changed after the seal"):
            ledger.calls(self.out)

    def test_a_run_whose_raw_calls_outnumber_its_usage_is_refused(self):
        # a call that ran and never reached usage.json is spend the ledger cannot see
        for raw, listed, said in (
            (("raw/claude/001.jsonl", "raw/claude/002.jsonl"), [candidate()],
             "2 candidate call(s) on record, 1 in usage.json"),
            (("raw/claude/001.jsonl", "dialogue/raw/001-01-client.jsonl"), [candidate()],
             "1 evaluator call(s) on record, 0 in usage.json"),
        ):  # fmt: skip
            with self.subTest(said=said):
                self.setUp()
                directory = self.run_of("01-T-B-r1", *listed, seal=False)
                for name in raw:
                    (directory / name).parent.mkdir(parents=True, exist_ok=True)
                    (directory / name).write_text("{}\n")
                bundle.seal(directory)
                with self.assertRaisesRegex(
                    ledger.Unreadable, re.escape(f"runs/01-T-B-r1: accounting incomplete: {said}")
                ):
                    ledger.calls(self.out)

    def test_a_run_whose_raw_calls_are_all_in_its_usage_is_read(self):
        directory = self.run_of(
            "01-T-B-r1", candidate(), evaluator(), evaluator("supervisor"), seal=False
        )
        for name in ("raw/claude/001.jsonl", "dialogue/raw/001-01-client.jsonl",
                     "dialogue/raw/001-01-supervisor.jsonl", "raw/claude/001.stderr",
                     "dialogue/raw/001-01-client.last"):  # fmt: skip
            (directory / name).parent.mkdir(parents=True, exist_ok=True)
            (directory / name).write_text("{}\n")
        bundle.seal(directory)
        self.assertEqual(len(ledger.calls(self.out)), 3)

    def test_a_judgment_that_is_not_sealed_is_not_skipped(self):
        (self.out / "judgments" / "J-1" / "record").mkdir(parents=True)
        with self.assertRaisesRegex(ledger.Unreadable, "judgments/J-1: not sealed"):
            ledger.calls(self.out)


class TestTally(Case):
    def test_calls_are_counted_by_role_and_judgments_apart(self):
        self.run_of("01-T-B-r1", candidate(), candidate(n=2), evaluator(), evaluator("supervisor"))
        self.judgment("J-1")
        self.judgment("J-2")
        table = self.table()
        self.assertEqual([table[k]["used"] for k in ledger.COUNTED], [2, 2, 2])

    def test_wall_time_is_every_calls(self):
        self.run_of("01-T-B-r1", candidate(wall=100.5), evaluator(wall=20.25))
        self.judgment("J-1", wall=30)
        self.assertEqual(self.table()["pilot_wall_seconds"]["used"], 150.75)

    def test_the_candidates_cost_is_summed_where_it_was_reported(self):
        self.run_of("01-T-A-r1", candidate(1.25), candidate(0.5, n=2), evaluator())
        row = self.table()["pilot_candidate_cost_usd"]
        self.assertEqual((row["used"], row["unobserved_calls"]), (1.75, 0))

    def test_a_cost_that_was_not_observed_is_not_inferred(self):
        self.run_of(
            "01-T-A-r1",
            candidate(1.25),
            candidate(None, "unavailable", n=2),
            candidate(0.4, "partial", n=3),
        )
        row = self.table()["pilot_candidate_cost_usd"]
        self.assertEqual((row["used"], row["unobserved_calls"]), (1.25, 2))

    def test_the_evaluators_tokens_are_its_calls_and_the_judges(self):
        self.run_of("01-T-B-r1", candidate(), evaluator(tokens=(100, 20)))
        self.judgment("J-1", tokens=(500, 50))
        row = self.table()["pilot_evaluator_tokens"]
        self.assertEqual((row["used"], row["unobserved_calls"]), (670, 0))

    def test_tokens_reported_in_part_are_not_observed(self):
        half = call("client", tokens=(figure(100), NONE))
        self.run_of("01-T-B-r1", candidate(), half, evaluator(cls="partial"))
        row = self.table()["pilot_evaluator_tokens"]
        self.assertEqual((row["used"], row["unobserved_calls"]), (0, 2))

    def refused_run(self, name, ended="QuotaExhausted", error="quota", said=None, seen=False):
        """A run whose exchange C006 ended `ended`, its Client call a
        `error` with `said` in its raw events, and no token figure."""
        said = said or "You have no credits remaining. Add credits to continue."
        last = evaluator(n="C006/1") if seen else call("client", n="C006/1")
        d = self.run_of(name, candidate(), evaluator(n="C005/1"), last, seal=False)
        raw = d / "dialogue" / "raw" / "006-01-client.jsonl"
        raw.parent.mkdir(parents=True)
        raw.write_text(json.dumps({"type": "error", "message": said}) + "\n")
        made = {"error": error, "raw_events": "/elsewhere/" + raw.name}
        exchange = {"question_id": "C006", "attempts": [{"attempt": 1, "client_call": made}],
                    "ended": ended}  # fmt: skip
        (d / "dialogue" / "partial.jsonl").write_text(json.dumps(exchange) + "\n")
        bundle.seal(d)
        return d

    def test_a_call_refused_for_credit_is_inferred_to_use_no_tokens(self):
        self.refused_run("01-T-C-r1")
        self.refused_run("02-T-C-r1", seen=True)  # a figure reported is kept as reported
        row = self.table()["pilot_evaluator_tokens"]
        self.assertEqual((row["used"], row["unobserved_calls"]), (360, 0))
        refused = [r for r in ledger.calls(self.out) if r.get("inferred")]
        self.assertEqual(
            [(r["where"], r["role"], r["call"], r["inferred"]) for r in refused],
            [("01-T-C-r1", "client", "C006/1", {"tokens": 0, "reason": ledger.REFUSED})],
        )

    def test_nothing_else_is_inferred(self):
        self.refused_run("01-T-C-r1", ended="dialogue_ended")  # the exchange ended otherwise
        self.refused_run("02-T-C-r1", error="nonzero_exit")  # not a quota error
        self.refused_run("03-T-C-r1", said="stream disconnected")  # no provider message
        row = self.table()["pilot_evaluator_tokens"]
        self.assertEqual((row["used"], row["unobserved_calls"]), (360, 3))
        self.assertFalse(any(r.get("inferred") for r in ledger.calls(self.out)))

    def test_each_limit_says_whether_it_is_enforced(self):
        table = self.table(pilot_judgments=None, pilot_evaluator_tokens=ledger.NOT_ENFORCED)
        self.assertEqual(
            {k: (row["limit"], row["enforced"]) for k, row in table.items()},
            {
                "pilot_candidate_calls": (40, True),
                "pilot_evaluator_calls": (200, True),
                "pilot_judgments": (None, False),
                "pilot_wall_seconds": (9000, True),
                "pilot_candidate_cost_usd": (50, True),
                "pilot_evaluator_tokens": ("not_enforced", False),
            },
        )
        self.assertEqual(
            sorted(table["pilot_judgments"]), ["enforced", "limit", "unobserved_calls", "used"]
        )


class TestWorstCase(unittest.TestCase):
    def most(self, what):
        return ledger.worst_case(what, LIMITS)

    def test_a_direct_run_is_one_candidate_call_within_the_runs_wall_limit(self):
        for arm in "AO":
            self.assertEqual(
                self.most(arm),
                (
                    {
                        "pilot_candidate_calls": 1,
                        "pilot_evaluator_calls": 0,
                        "pilot_judgments": 0,
                        "pilot_wall_seconds": 605,
                    },
                    {"run_wall_seconds": 600, "grace_seconds": 5},
                ),
            )

    def test_an_exchange_is_two_calls_an_attempt_and_a_run_has_its_question_limit(self):
        # 5 questions x (2 revisions + 1) attempts x 2 calls
        for arm in "BC":
            self.assertEqual(self.most(arm)[0]["pilot_evaluator_calls"], 30)

    def test_arm_c_makes_one_candidate_call_a_round(self):
        most, inputs = self.most("C")
        self.assertEqual(most["pilot_candidate_calls"], 8)
        self.assertEqual(
            inputs,
            {
                "run_wall_seconds": 600,
                "client_questions_per_run": 5,
                "supervisor_revisions_per_reply": 2,
                "arm_c_rounds_per_run": 8,
                "grace_seconds": 5,
            },
        )

    def test_arm_b_makes_at_most_its_turns(self):
        most, inputs = self.most("B")
        self.assertEqual(most["pilot_candidate_calls"], 6)
        self.assertEqual(inputs["arm_b_turns_per_run"], 6)
        self.assertNotIn("arm_c_rounds_per_run", inputs)
        self.assertNotIn("arm_b_turns_per_run", self.most("C")[1])

    def test_a_judgment_is_one_call_within_its_timeout(self):
        self.assertEqual(
            self.most("judgment"),
            (
                {
                    "pilot_candidate_calls": 0,
                    "pilot_evaluator_calls": 0,
                    "pilot_judgments": 1,
                    "pilot_wall_seconds": 305,
                },
                {"judgment_timeout_seconds": 300, "grace_seconds": 5},
            ),
        )


class TestRefusal(Case):
    def test_within_every_limit_the_next_one_may_start(self):
        self.run_of("01-T-B-r1", candidate(), evaluator())
        self.judgment("J-1")
        for what in ("A", "B", "C", "O", "judgment"):
            self.assertIsNone(self.refusal(what))

    def test_a_count_is_reserved_before_the_run(self):
        self.run_of("01-T-C-r1", *[candidate(n=n) for n in range(1, 6)])
        self.assertIsNone(self.refusal("C", pilot_candidate_calls=13))  # 5 + 8
        self.assertEqual(
            self.refusal("C", pilot_candidate_calls=12),
            "the budget pilot_candidate_calls would not hold: 5 used + 8 at most for the next "
            'C > 12 (from {"arm_c_rounds_per_run": 8, "client_questions_per_run": 5, '
            '"grace_seconds": 5, "run_wall_seconds": 600, "supervisor_revisions_per_reply": 2})',
        )
        self.assertIsNone(self.refusal("A", pilot_candidate_calls=12))

    def test_the_evaluators_calls_are_reserved_for_the_arms_that_have_a_client(self):
        self.run_of("01-T-B-r1", candidate(), *[evaluator(n=n) for n in range(10)])
        self.assertIn("10 used + 30 at most", self.refusal("B", pilot_evaluator_calls=39))
        self.assertIsNone(self.refusal("B", pilot_evaluator_calls=40))
        self.assertIsNone(self.refusal("A", pilot_evaluator_calls=10))

    def test_wall_time_is_reserved_with_the_grace_of_a_call_cut_at_its_limit(self):
        # a call that times out is measured through proc.GRACE more: what is
        # left must hold the limit and the grace, not the limit alone
        self.assertEqual(ledger.proc.GRACE, 5)
        self.run_of("01-T-A-r1", candidate(wall=500))
        for arm in "ABCO":
            self.assertIn(
                "pilot_wall_seconds would not hold: 500 used + 605 at most",
                self.refusal(arm, pilot_wall_seconds=1100),  # left == run_wall_seconds
            )
            self.assertIsNone(self.refusal(arm, pilot_wall_seconds=1105))  # + the grace
        self.assertIn("+ 305 at most", self.refusal("judgment", pilot_wall_seconds=800))
        self.assertIsNone(self.refusal("judgment", pilot_wall_seconds=805))

    def test_a_judgment_is_reserved(self):
        self.judgment("J-1")
        self.assertIsNone(self.refusal("judgment", pilot_judgments=2))
        self.judgment("J-2")
        self.assertIn(
            "pilot_judgments would not hold: 2 used + 1 at most for the next judgment > 2",
            self.refusal("judgment", pilot_judgments=2),
        )
        self.assertIsNone(self.refusal("A", pilot_judgments=2))

    def test_arm_bs_candidate_calls_are_reserved_too(self):
        self.run_of("01-T-B-r1", *[candidate(n=n) for n in range(1, 4)])
        self.assertIsNone(self.refusal("B", pilot_candidate_calls=9))  # 3 + 6
        self.assertIn(
            "pilot_candidate_calls would not hold: 3 used + 6 at most for the next B > 8",
            self.refusal("B", pilot_candidate_calls=8),
        )

    def test_a_usage_limit_that_is_reached_refuses_the_next_run(self):
        self.run_of("01-T-A-r1", candidate(30), candidate(20, n=2))
        self.assertEqual(
            self.refusal("A"), "the budget pilot_candidate_cost_usd is reached: 50 used of 50"
        )
        self.assertIsNone(self.refusal("A", pilot_candidate_cost_usd=50.01))
        self.run_of("02-T-B-r1", evaluator(tokens=(900, 100)))
        self.assertIn(
            "pilot_evaluator_tokens is reached",
            self.refusal("judgment", pilot_candidate_cost_usd=99, pilot_evaluator_tokens=1000),
        )

    def test_usage_that_was_not_observed_refuses_the_next_run(self):
        self.run_of("01-T-A-r1", candidate(None, "unavailable"))
        self.assertEqual(
            self.refusal("A"),
            "the budget pilot_candidate_cost_usd cannot be shown to hold: 1 call(s) on record "
            "reported no figure for it, and none is inferred",
        )

    def test_a_limit_that_is_not_enforced_is_not_compared(self):
        self.run_of("01-T-A-r1", candidate(None, "unavailable"), candidate(99, n=2))
        self.assertIsNone(self.refusal("A", pilot_candidate_cost_usd=ledger.NOT_ENFORCED))
        self.assertIsNone(self.refusal("A", pilot_candidate_cost_usd=None))


if __name__ == "__main__":
    unittest.main()
