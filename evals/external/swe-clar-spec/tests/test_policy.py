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
TITLE = "**[em] · Q1 · Colour**"
LINE = "Recommended option: blue"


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
            ("Recommended option: blue. Is the lid on?", False),
            ("Recommended option: blue。蓋子呢？", False),
            (ONE, False),
            ("Recommended option:\nblue", False),
            ("\n", False),
        ):
            with self.subTest(text):
                self.assertIs(decision_policy.only_recommendations(text, NONE), only)

    def test_a_title_that_adds_nothing_is_passed_over(self):
        line = "\n\nRecommended option: blue"
        for title, asked in (
            ("**[em] · follow-up**", NONE),
            ("**[product][em] · follow-up**", NONE),
            ("**[review] · question**", NONE),
            (TITLE, TITLE + "\n\n" + NONE),
            ("**Q1 · Colour**", "\n**Q1 · Colour**\n" + NONE),
            (TITLE + " (story-level)", TITLE + " (story-level)\n\n" + NONE),
            ("**[em] · question · Colour**", "**[em] · question · Colour**\n" + NONE),
        ):
            with self.subTest(title):
                self.assertTrue(decision_policy.only_recommendations(title + line, asked))

    def test_a_title_that_says_something_is_content(self):
        line = "\n\nRecommended option: blue"
        follow_up, asked = "**[em] · follow-up**", TITLE + "\n\n" + NONE
        for text in (
            TITLE.replace("Q1", "Q2") + line,
            TITLE.replace("Colour", "Is the lid on?") + line,
            TITLE.replace("[em]", "[qa]") + line,
            TITLE + " Is the lid on?" + line,
            follow_up + " Is the lid on?" + line,
            "**[em] · follow-up · Is the lid on?**" + line,
            "**[is the lid on?] · follow-up**" + line,
            "**[em] · question**" + line,
            "**[review] · question · Is the lid on?**" + line,
            "**Colour**" + line,
            follow_up + "\n" + follow_up + line,
            TITLE + "\n" + follow_up + line,
            line + "\n" + follow_up,
            TITLE,
            follow_up,
        ):
            with self.subTest(text):
                self.assertFalse(decision_policy.only_recommendations(text, asked))
        # a repeated line that is no title of the plugin's
        self.assertFalse(
            decision_policy.only_recommendations("**Colour**" + line, "**Colour**\n" + NONE)
        )

    def test_an_unknown_client_status_decides_nothing(self):
        with self.assertRaises(ValueError):
            decide(ONE, "maybe")

    def test_the_plugins_format_is_read_as_439_reads_it(self):
        for name in ("ITEM", "TITLE"):
            self.assertEqual(getattr(decision_policy, name), getattr(hil, name))
        for text in (ONE, TWO, NONE, "(a) x ← ✅ recommended (b) y", "← ✅ recommended"):
            found = decision_policy.recommendations(text)
            theirs = hil.recommended(text)
            self.assertEqual(found[0] if len(found) == 1 else None, theirs and f"({theirs})")


# (name, the candidate's messages on one item, the roles' replies, the last
# source), and limits other than scripted.LIMITS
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
    ("asked, then the line", [NONE, LINE], not_defined(), "delegated_recommendation"),
    (
        "asked, then two lines",
        [NONE, LINE + "\n" + LINE.replace("blue", "red")],
        not_defined(),
        "unresolved",
    ),
    (
        "the line at the question limit",
        [NONE, LINE],
        not_defined(),
        "delegated_recommendation",
        {"client_questions_per_run": 1},
    ),
    (
        "the line costs no question",
        [NONE, LINE, ONE],
        [*not_defined(), *answered("Red.")],
        "client_answer",
        {"client_questions_per_run": 2},
    ),
    (
        "asked, answered, then the line",
        [NONE, "And the lid?", LINE],
        [*not_defined(), *answered("On.")],
        "delegated_recommendation",
    ),
    (
        "asked, then a question on the line itself",
        [NONE, LINE + ". Is the lid on?"],
        [*not_defined(), *answered("On.")],
        "client_answer",
    ),
    (
        "asked, delegated, then the line",
        [NONE, ONE, LINE],
        not_defined() * 2,
        "delegated_recommendation",
    ),
    (
        "asked, answered, then no recommendation",
        [NONE, "And the lid?", NONE],
        [*not_defined(), *answered("On."), *not_defined()],
        "unresolved",
    ),
    (
        "a question past the limit",
        [NONE, LINE, ONE],
        not_defined(),
        "terminal_error",
        {"client_questions_per_run": 1},
    ),
    ("asked, then a contract conflict", [NONE, ONE], [*not_defined(), *CONFLICT], "terminal_error"),
    ("a contract conflict", [ONE], CONFLICT, "terminal_error"),
]


class TestArmsShareOnePath(Case):
    def seen(self, dialogue):
        """What must not differ between the arms: each exchange without its ids
        and its wording, and whether it counted as a question to the Client."""
        records, n = dialogue.records(), {None: None}
        for i, r in enumerate(records):
            n[r["question_id"]] = i
        return [
            {
                "client": r["client"],
                "decision": r["decision"],
                "follows": n[r["follows_request"]],
                "settles": n[r["settles_request"]],
                "counted": bool(r["attempts"]),
            }
            for r in records
        ]

    def test_both_arms_decide_alike(self):
        for name, messages, replies, source, *limits in SCENARIOS:
            limits = limits[0] if limits else {}
            for title in (TITLE, "**[em] · follow-up**"):
                with self.subTest(name, title=title):
                    # arm C's loop titles every message, arm B's candidate none
                    titled = [(title if n else TITLE) + "\n\n" + m
                              for n, m in enumerate(messages)]  # fmt: skip
                    tag = f"{name} {title[-11:-2]}"
                    b = self.dialogue(replies, name=f"b {tag}", **limits)
                    for n, text in enumerate(messages):
                        b.ask(f"q{n}", text, "candidate", {"session_id": "s"})
                    calls = self.calls()
                    c = self.dialogue(replies, name=f"c {tag}", **limits)
                    forge = Forge(self.tmp / f"forge {tag}", c)
                    for text in titled:
                        forge.ask_on_thread("T1", text)
                        forge.step()
                    self.assertEqual(self.seen(b), self.seen(c))
                    self.assertEqual(calls, self.calls())
                    self.assertEqual(self.seen(b)[-1]["decision"]["source"], source)
                    # both keep the candidate's words, title and all
                    self.assertEqual([r["asked"] for r in b.records()], messages)
                    self.assertEqual([r["asked"] for r in c.records()], titled)
                    self.assertEqual([r["sent"] for r in forge.records("question")], titled)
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
