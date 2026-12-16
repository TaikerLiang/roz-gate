#!/usr/bin/env python3
"""The recommended-option decision policy (#479, issue § 9), alone and through
both arms' paths.

    python3 tests/test_policy.py

No model, no network. Arm B's path is `Dialogue.ask`; arm C's is the trusted
holder on the #439 forge stub, which calls the same `ask`.
"""

import json
import os
import sys
import unittest
from pathlib import Path

CODE = Path(os.environ.get("SPEC_EVAL_DIR") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(CODE))
import decision_policy  # noqa: E402
from forge import Forge  # noqa: E402
from holder import hil  # noqa: E402
from scripted import CONFLICT, Case, answered, not_defined  # noqa: E402

ONE = "Which colour?\n- (a) red\n- (b) blue ← ✅ recommended"
TWO = "Which colour?\n- (a) red ← ✅ recommended\n- (b) blue ← ✅ recommended"
NONE = "Which colour?\n- (a) red\n- (b) blue"


def decide(text, status="not_answered", reply="Not written down.", requests=0, limit=1):
    return decision_policy.decide(text, status, reply, requests, limit)


class TestDecide(unittest.TestCase):
    def test_a_client_answer_wins_over_the_recommendation(self):
        for reply in ("Red.", "No, blue is wrong: red.", "That contradicts what I said: red."):
            out = decide(ONE, "answered", reply)
            self.assertEqual((out["source"], out["final_response"]), ("client_answer", reply))
            self.assertIsNone(out["selected_option"])

    def test_a_terminal_error_is_never_filled_in(self):
        out = decide(ONE, "terminal", None)
        self.assertEqual((out["source"], out["final_response"]), ("terminal_error", None))
        self.assertIsNone(out["selected_option"])

    def test_one_recommended_option_is_accepted_as_delegated(self):
        out = decide(ONE)
        self.assertEqual((out["source"], out["selected_option"]),
                         ("delegated_recommendation", "(b)"))  # fmt: skip
        self.assertEqual(
            out["final_response"],
            "Not written down.\n\n(b) — I accept your recommended option.",
        )

    def test_the_parts_of_a_decision_are_recorded_apart(self):
        out = decide(ONE)
        self.assertEqual(
            (out["client_response"], out["recommendations"], out["policy"]),
            ("Not written down.", ["(b)"], decision_policy.POLICY),
        )

    def test_two_recommended_options_are_never_chosen_between(self):
        for text in (TWO, "Recommended option: red\nRecommended option: blue"):
            for requests in (0, 1):
                out = decide(text, requests=requests)
                self.assertIsNone(out["selected_option"])
                self.assertEqual(len(out["recommendations"]), 2)

    def test_a_missing_recommendation_is_asked_for_once(self):
        self.assertEqual(decide(NONE)["source"], "recommendation_requested")
        self.assertEqual(decide(NONE, requests=1)["source"], "unresolved")
        self.assertEqual(decide(NONE, limit=0)["source"], "unresolved")

    def test_the_requested_form_is_the_one_read(self):
        out = decide("Sure.\n\nrecommended option: blue, as the lid is blue\n")
        self.assertEqual(out["selected_option"], "blue, as the lid is blue")
        self.assertIn("Recommended option:", decision_policy.REQUEST)

    def test_the_request_asks_for_a_message_with_only_the_line(self):
        self.assertIn("holds only one line", decision_policy.REQUEST)
        self.assertIn("after your usual title line, if you use one", decision_policy.REQUEST)
        self.assertIn("separate message", decision_policy.REQUEST)
        for text, only in (
            ("Recommended option: blue", True),
            ("\n recommended option: a\n\nRecommended option: b\n", True),
            ("Recommended option: blue\nAnd the lid?", False),
            (ONE, False),
            ("**[em] · follow-up**\n\nRecommended option: blue", False),
            ("Recommended option:\nblue", False),
            ("\n", False),
        ):
            with self.subTest(text):
                self.assertIs(decision_policy.only_recommendations(text), only)

    def test_an_unknown_client_status_decides_nothing(self):
        with self.assertRaises(ValueError):
            decide(ONE, "maybe")

    def test_the_plugins_format_is_read_as_439_reads_it(self):
        for text in (ONE, TWO, NONE, "(a) x ← ✅ recommended (b) y", "← ✅ recommended"):
            found = decision_policy.recommendations(text)
            theirs = hil.recommended(text)
            self.assertEqual(found[0] if len(found) == 1 else None, theirs and f"({theirs})")


# (name, the candidate's messages on one item, the roles' replies, the last source)
SCENARIOS = [
    ("the client answers", [ONE], answered("Red."), "client_answer"),
    ("delegated", [ONE], not_defined(), "delegated_recommendation"),
    ("asked, then delegated", [NONE, ONE], not_defined() * 2, "delegated_recommendation"),
    ("asked, then unresolved", [NONE, NONE], not_defined() * 2, "unresolved"),
    ("ambiguous, then unresolved", [TWO, TWO], not_defined() * 2, "unresolved"),
    ("asked, then answered", [NONE, ONE], [*not_defined(), *answered("Red.")], "client_answer"),
    (
        "asked, then the line and another question",
        [NONE, "Recommended option: blue\n\nAnd the lid?"],
        [*not_defined(), *answered("On.")],
        "client_answer",
    ),
    (
        "asked, then the line and a point left open",
        [NONE, "Recommended option: blue\n\nAnd the lid?"],
        not_defined() * 2,
        "delegated_recommendation",
    ),
    ("asked, then a contract conflict", [NONE, ONE], [*not_defined(), *CONFLICT], "terminal_error"),
    ("a contract conflict", [ONE], CONFLICT, "terminal_error"),
]


class TestArmsShareOnePath(Case):
    def test_both_arms_decide_alike(self):
        for name, messages, replies, source in SCENARIOS:
            with self.subTest(name):
                b = self.dialogue(replies, name=f"b {name}")
                # what the plugin's loop posts: an item title, then the text
                posted = ["**[em] · Q1 · Colour**\n\n" + m for m in messages]
                for n, text in enumerate(posted):
                    b.ask(f"q{n}", text, "candidate", {"session_id": "s"})
                c = self.dialogue(replies, name=f"c {name}")
                forge = Forge(self.tmp / f"forge {name}", c)
                for text in posted:
                    forge.ask_on_thread("T1", text)
                    forge.step()
                both = [
                    [
                        {k: r[k] for k in ("asked", "client", "decision", "settles_request")}
                        for r in d.records()
                    ]
                    for d in (b, c)
                ]
                self.assertEqual(*both)
                self.assertEqual(both[0][-1]["decision"]["source"], source)
                # and what each candidate reads is the decision's final response
                sent = [r["decision"]["final_response"] for r in b.records()]
                self.assertEqual(forge.replies("T1"), [x for x in sent if x is not None])

    def test_both_arms_give_the_roles_the_same_payload(self):
        b = self.dialogue(answered("Red."), name="b")
        b.ask("q", "**[em] · Q1 · Colour**\n\n" + ONE, "candidate", {"session_id": "s"})
        first = [self.prompt(1), self.prompt(2)]
        forge = Forge(self.tmp / "forge", self.dialogue(answered("Red."), name="c"))
        forge.ask_on_thread("T1", "**[em] · Q1 · Colour**\n\n" + ONE)
        forge.step()
        self.assertEqual(json.dumps([self.prompt(1), self.prompt(2)]), json.dumps(first))


if __name__ == "__main__":
    unittest.main()
