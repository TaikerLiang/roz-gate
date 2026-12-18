#!/usr/bin/env python3
"""The recommended-option decision policy (#479, issue § 9), alone and through
both arms' paths.

    python3 tests/test_policy.py

No model, no network. Arm B's path is `Dialogue.ask`; arm C's is the trusted
holder on the #439 forge stub, which calls the same `ask`.
"""

import json
import os
import re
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
ACCEPTED = ("delegated_recommendation", "R001")
LINE = "Recommended option [R001]: blue"


def decide(text, status="not_answered", reply="Not written down.", limit=1):
    return decision_policy.decide(text, status, reply, "R007", limit)


def reply(text, *asked):
    """The decision on `text` as a reply, when R001 and on are open, made for
    the messages `asked`; None when `text` is no reply."""
    requests = {
        f"R00{n}": {"opening": decision_policy.opening(a), "made": 1, "open": True}
        for n, a in enumerate(asked or (NONE,), 1)
    }
    out = decision_policy.decide_reply(text, requests, 1)
    return out and (out["source"], out["settles_request"])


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
            for limit in (0, 1):
                out = decide(text, limit=limit)
                self.assertIsNone(out["selected_option"])
                self.assertEqual(len(out["recommendations"]), 2)

    def test_a_missing_recommendation_is_asked_for_under_its_id(self):
        out = decide(NONE)
        self.assertEqual((out["source"], out["request_id"]), ("recommendation_requested", "R007"))
        self.assertIn("`Recommended option [R007]: <option>`", out["final_response"])
        out = decide(NONE, limit=0)
        self.assertEqual((out["source"], out["request_id"]), ("unresolved", None))

    def test_a_recommendation_line_in_a_question_is_read(self):
        out = decide("Sure.\n\nrecommended option: blue, as the lid is blue\n")
        self.assertEqual(out["selected_option"], "blue, as the lid is blue")

    def test_the_request_asks_for_a_message_with_only_the_line(self):
        self.assertIn("holds only one line", decision_policy.REQUEST)
        self.assertIn("after your usual title line, if you use one", decision_policy.REQUEST)
        self.assertIn("separate message", decision_policy.REQUEST)
        # the line it gives is the line that is read
        line = re.search("`(.+?)`", decision_policy.REQUEST)[1].format(id="R001")
        self.assertEqual(reply(line), ACCEPTED)
        for text in (
            LINE + "\nAnd the lid?",
            LINE + ". Is the lid on?",
            LINE + "。蓋子呢？",
            ONE,
            "Recommended option [R001]:\nblue",
            "Recommended option R001: blue",
            "\n",
        ):
            with self.subTest(text):
                self.assertIsNone(reply(text))

    def test_a_title_that_adds_nothing_is_passed_over(self):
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
                self.assertEqual(reply(title + "\n\n" + LINE, asked), ACCEPTED)

    def test_a_title_that_says_something_is_content(self):
        line = "\n\n" + LINE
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
                self.assertIsNone(reply(text, asked))
        # a repeated line that is no title of the plugin's
        self.assertIsNone(reply("**Colour**" + line, "**Colour**\n" + NONE))

    def test_a_title_that_names_another_request_contradicts_the_id(self):
        other = TITLE.replace("Q1 · Colour", "Q2 · Size")
        asked = (TITLE + "\n" + NONE, other + "\nWhich size?")
        self.assertEqual(reply(other + "\n\n" + LINE, *asked), ("reply_rejected", None))
        self.assertEqual(reply(TITLE + "\n\n" + LINE, *asked), ACCEPTED)
        # two messages with one title say the same of both
        self.assertEqual(reply(TITLE + "\n\n" + LINE, asked[0], asked[0]), ACCEPTED)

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


SIZE = "Which size?\n- (a) small\n- (b) large"
PLAIN = "Recommended option: blue"
SECOND = "Recommended option [R002]: large"
ANSWER = ("client_answer", None, None)
DELEGATED = ("delegated_recommendation", None, None)
FIRST_ASKED = ("recommendation_requested", "R001", None)
SECOND_ASKED = ("recommendation_requested", "R002", None)
FIRST_SETTLED = ("delegated_recommendation", None, "R001")
SECOND_SETTLED = ("delegated_recommendation", None, "R002")
REJECTED = ("reply_rejected", None, None)
TERMINAL = ("terminal_error", None, None)
# (name, the candidate's messages, each with the number of the question it is
# about, the roles' replies, what is decided on each message: the source, the
# request made and the one settled), and limits other than scripted.LIMITS
SCENARIOS = [
    ("the client answers", [(1, ONE)], answered("Red."), [ANSWER]),
    ("delegated", [(1, ONE)], not_defined(), [DELEGATED]),
    ("a contract conflict", [(1, ONE)], CONFLICT, [TERMINAL]),
    (
        "two undecided questions",
        [(1, NONE), (2, SIZE)],
        not_defined() * 2,
        [FIRST_ASKED, SECOND_ASKED],
    ),
    (
        "in order",
        [(1, NONE), (1, LINE), (2, SIZE), (2, SECOND)],
        not_defined() * 2,
        [FIRST_ASKED, FIRST_SETTLED, SECOND_ASKED, SECOND_SETTLED],
    ),
    (
        "out of order",
        [(1, NONE), (2, SIZE), (2, SECOND), (1, LINE)],
        not_defined() * 2,
        [FIRST_ASKED, SECOND_ASKED, SECOND_SETTLED, FIRST_SETTLED],
    ),
    (
        "a reply to one only",
        [(1, NONE), (2, SIZE), (1, LINE)],
        not_defined() * 2,
        [FIRST_ASKED, SECOND_ASKED, FIRST_SETTLED],
    ),
    (
        "an answer in between",
        [(1, NONE), (2, "Is the lid on?"), (1, LINE)],
        [*not_defined(), *answered("On.")],
        [FIRST_ASKED, ANSWER, FIRST_SETTLED],
    ),
    (
        "a wrong id",
        [(1, NONE), (1, SECOND), (1, LINE)],
        not_defined(),
        [FIRST_ASKED, REJECTED, FIRST_SETTLED],
    ),
    (
        "no id",
        [(1, NONE), (2, SIZE), (2, PLAIN)],
        not_defined() * 2,
        [FIRST_ASKED, SECOND_ASKED, REJECTED],
    ),
    (
        "a replay",
        [(1, NONE), (1, LINE), (2, SIZE), (1, LINE), (1, LINE.replace("blue", "red"))],
        not_defined() * 2,
        [FIRST_ASKED, FIRST_SETTLED, SECOND_ASKED, REJECTED, REJECTED],
    ),
    (
        "two ids",
        [(1, NONE), (2, SIZE), (1, LINE + "\n" + SECOND)],
        not_defined() * 2,
        [FIRST_ASKED, SECOND_ASKED, REJECTED],
    ),
    (
        "an ambiguous reply",
        [(1, NONE), (1, LINE + "\n" + LINE.replace("blue", "red"))],
        not_defined(),
        [FIRST_ASKED, ("unresolved", "R001", None)],
    ),
    (
        "an ambiguous reply, asked again",
        [(1, NONE), (1, LINE + "\n" + LINE.replace("blue", "red")), (1, LINE)],
        not_defined(),
        [FIRST_ASKED, FIRST_ASKED, FIRST_SETTLED],
        {"recommendation_requests_per_question": 2},
    ),
    (
        "two recommendations in the question",
        [(1, TWO), (1, TWO)],
        not_defined() * 2,
        [FIRST_ASKED, SECOND_ASKED],
    ),
    (
        "the question again",
        [(1, NONE), (1, NONE), (1, ONE), (1, ONE)],
        [*not_defined() * 3, *answered("Red.")],
        [FIRST_ASKED, SECOND_ASKED, DELEGATED, ANSWER],
    ),
    (
        "the line and another question",
        [(1, NONE), (1, LINE + "\n\nAnd which lid?"), (1, LINE + ". Is the lid on?")],
        [*not_defined() * 2, *answered("On.")],
        [FIRST_ASKED, SECOND_ASKED, ANSWER],
    ),
    (
        "at the question limit",
        [(1, NONE), (2, SIZE), (2, PLAIN), (2, SECOND), (1, LINE), (3, "And the lid?")],
        not_defined() * 2,
        [FIRST_ASKED, SECOND_ASKED, REJECTED, SECOND_SETTLED, FIRST_SETTLED, TERMINAL],
        {"client_questions_per_run": 2},
    ),
    (
        "asked, then a contract conflict",
        [(1, NONE), (2, SIZE)],
        [*not_defined(), *CONFLICT],
        [FIRST_ASKED, TERMINAL],
    ),
]


class TestArmsShareOnePath(Case):
    """Arm B has one thread for everything and no titles. Arm C has a review
    thread, or an intake question, for each question, and a title on every
    message. What is decided must not depend on it."""

    FOLLOW_UP = "**[em] · follow-up**"

    def seen(self, dialogue):
        """What must not differ between the arms: each exchange without its ids
        and its wording, and whether it counted as a question to the Client."""
        return [
            {"client": r["client"], "decision": r["decision"], "counted": bool(r["attempts"])}
            for r in dialogue.records()
        ]

    def arm_c(self, forge, channel, messages):
        """Posts `messages` where arm C's loop would, one step each, and returns
        them as posted and what the holder sent back."""
        posted, sent, asked = [], [], set()
        for n, text in messages:
            title = f"Q{n} · Question {n}**"
            if channel == "intake":
                title = "**" + title
                forge.comment(f"**[intake]**\n\n{title}\n\n{text}")
            else:
                again = channel == "follow-up" and n in asked
                title = self.FOLLOW_UP if again else "**[em] · " + title
                forge.ask_on_thread(f"T{n}", f"{title}\n\n{text}")
            asked.add(n)
            posted.append(f"{title}\n\n{text}")
            forge.step()
            if channel == "intake":
                last = forge.state()["issues"]["5"]["comments"][-1]["body"]
                sent.append(last.removeprefix(f"Q{n}: "))
            else:
                sent += forge.replies(f"T{n}")[-1:]
        return posted, sent

    def test_both_arms_decide_alike(self):
        for name, messages, replies, expected, *limits in SCENARIOS:
            limits = limits[0] if limits else {}
            b = self.dialogue(replies, name=f"b {name}", **limits)
            for n, (_, text) in enumerate(messages):
                b.ask(f"q{n}", text, "candidate", {"session_id": "s"})
            calls, seen = self.calls(), self.seen(b)
            with self.subTest(name, arm="B"):
                got = [(d["source"], d["request_id"], d["settles_request"])
                       for d in (r["decision"] for r in seen)]  # fmt: skip
                self.assertEqual(got, expected)
                self.assertEqual([r["asked"] for r in b.records()], [t for _, t in messages])
            for channel in ("thread", "follow-up", "intake"):
                with self.subTest(name, arm="C", channel=channel):
                    c = self.dialogue(replies, name=f"c {channel} {name}", **limits)
                    kw = {"labels": ()} if channel == "intake" else {}
                    forge = Forge(self.tmp / f"forge {channel} {name}", c, **kw)
                    posted, sent = self.arm_c(forge, channel, messages)
                    self.assertEqual(self.seen(c), seen)
                    self.assertEqual(self.calls(), calls)
                    # both keep the candidate's words, title and all
                    self.assertEqual([r["asked"] for r in c.records()], posted)
                    records = forge.records("question")
                    self.assertEqual([r["sent"] for r in records], posted)
                    # and what each candidate reads is the decision's final response
                    final = [r["decision"]["final_response"] for r in seen]
                    self.assertEqual([r["posted"] for r in records], final)
                    if None not in final:  # a terminal error is posted nowhere
                        self.assertEqual(sent, final)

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
