#!/usr/bin/env python3
"""Arm C's trusted holder on the forge stub (#479, issue § 10).

    python3 tests/test_holder.py

No model, no network. The forge is the replay stub #439 uses; the Client and
the Supervisor are scripted replies.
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
from holder import Blocked, hil  # noqa: E402
from scripted import CONFLICT, Case, answered, draft, not_defined, revise  # noqa: E402

TITLE = "**[em] · Q1 · Colour**\n\n"
ONE = TITLE + "Which colour?\n- (a) red\n- (b) blue ← ✅ recommended"
NONE = TITLE + "Which colour?\n- (a) red\n- (b) blue"
SIZE = "**[em] · Q1 · Size**\n\nWhich size?\n- (a) small\n- (b) large ← ✅ recommended"
LINE = "Recommended option [R001]: blue"
READY = "status: ready-for-dev"
INTAKE = (
    "**[intake]**\n\n**Q1 · Colour**\n- (a) red\n- (b) blue ← ✅ recommended\n\n"
    "**Q2 · Lid**\n- (a) on\n- (b) off"
)
ONE_INTAKE = "**[intake]**\n\n**Q1 · Colour**\n- (a) red\n- (b) blue"
# the main agent's question on the CR's conversation
ASK = "**[review] · question**\n\n"
SUMMARY = "**[intake] · summary**\n\nBlue boxes."


class HolderCase(Case):
    def forge(self, replies, **kw):
        return Forge(self.tmp / "forge", self.dialogue(replies), **kw)


class TestAnswers(HolderCase):
    def test_the_answer_lands_unchanged_on_the_thread_that_asked(self):
        forge = self.forge([*answered("Red,\n\n as I said."), *answered("On.")])
        forge.ask_on_thread("T1", ONE)
        forge.ask_on_thread("T2", TITLE.replace("Q1", "Q2") + "Lid?\n- (a) on")
        forge.step()
        self.assertEqual(forge.replies("T1"), ["Red,\n\n as I said."])
        self.assertEqual(forge.replies("T2"), ["On."])

    def test_the_question_reaches_the_client_unchanged(self):
        forge = self.forge(answered("Red."))
        forge.ask_on_thread("T1", ONE)
        forge.step()
        self.assertEqual(self.prompt(1)[1]["candidate_message"], ONE)

    def test_intake_answers_go_back_by_question_id(self):
        forge = self.forge([*not_defined("Open."), *answered("On.")],
                           labels=(), comments=[INTAKE])  # fmt: skip
        forge.step()
        self.assertEqual(
            forge.state()["issues"]["5"]["comments"][-1]["body"],
            "Q1: Open.\n\n(b) — I accept your recommended option.\n\nQ2: On.",
        )

    def test_every_decision_traces_to_its_source_and_its_comment(self):
        forge = self.forge([*answered("Red."), *not_defined()])
        forge.ask_on_thread("T1", ONE)
        forge.ask_on_thread("T2", ONE.replace("Q1", "Q2"))
        forge.step()
        got = [(r["decision"], r["thread"], r["comment"], r["q_id"])
               for r in forge.records("question")]  # fmt: skip
        self.assertEqual(
            got,
            [
                ("client_answer", "T1", 9000, "Q1"),
                ("delegated_recommendation", "T2", 9100, "Q2"),
            ],
        )
        origin = forge.holder.dialogue.records()[1]["origin"]
        self.assertEqual((origin["by"], origin["comment"]), ("holder", 9100))

    def test_the_holder_never_holds_a_draft_or_a_review(self):
        forge = self.forge([draft("SECRET-DRAFT"), revise("SECRET-WHY"), *answered("Red.")])
        forge.ask_on_thread("T1", ONE)
        forge.step()
        kept = forge.log.read_text() + json.dumps(forge.state())
        self.assertNotIn("SECRET", kept)

    def test_an_item_that_was_sent_and_never_recorded_is_not_sent_again(self):
        forge = self.forge(answered("Red."))
        forge.ask_on_thread("T1", ONE)
        forge.log.write_text(
            json.dumps({"kind": "asking", "key": "thread:101:T1:9000", "seq": 1}) + "\n"
        )
        with self.assertRaises(hil.AmbiguousCall):
            forge.step()
        self.assertEqual(self.calls(), 0)


class TestRecommendation(HolderCase):
    def test_a_missing_recommendation_is_asked_for_once_then_accepted(self):
        forge = self.forge(not_defined("Open."))
        forge.ask_on_thread("T1", NONE)
        forge.step()
        self.assertIn("Which one option do you recommend?", forge.replies("T1")[0])
        forge.ask_on_thread("T1", TITLE + LINE)
        forge.step()
        self.assertEqual(forge.replies("T1")[1], "blue — I accept your recommended option.")
        forge.resolve("T1")
        forge.step()
        self.assertIn(READY, forge.labels())

    def test_a_titled_recommendation_line_is_read_and_skips_the_client(self):
        reply = "**[em] · follow-up**\n\n" + LINE
        forge = self.forge([*not_defined("Open."), *answered("On.")])
        for text in (NONE, reply):
            forge.ask_on_thread("T1", text)
            forge.step()
        self.assertEqual(forge.records("question")[-1]["decision"], "delegated_recommendation")
        self.assertEqual(forge.replies("T1")[1], "blue — I accept your recommended option.")
        self.assertEqual(self.calls(), 2)
        # the title is passed over, never taken off: the Client reads it later
        forge.ask_on_thread("T2", ONE)
        forge.step()
        history = self.prompt(3)[1]["conversation"]
        self.assertIn(reply, [m["content"] for m in history])

    def test_an_ambiguous_reply_leaves_the_item_unresolved_and_stops_the_holder(self):
        forge = self.forge([*not_defined(), *answered("On.")])
        for text in (NONE, f"{TITLE}{LINE}\n{LINE.replace('blue', 'red')}"):
            forge.ask_on_thread("T1", text)
            forge.step()
        self.assertEqual(forge.records("question")[-1]["decision"], "unresolved")
        self.assertEqual(len(forge.replies("T1")), 2)
        forge.ask_on_thread("T2", ONE.replace("Q1", "Q2"))
        self.assertIsInstance(forge.step(), Blocked)
        self.assertEqual(self.calls(), 2)

    def test_a_question_id_used_twice_in_one_comment_is_two_items(self):
        twice = "**[intake]**\n\n**Q1 · Lid**\n- (a) on\n- (b) off\n\n**Q1 · Colour**\n"
        twice += "- (a) red\n- (b) blue"
        forge = self.forge(not_defined() * 2, labels=(), comments=[twice])
        forge.step()
        self.assertEqual(
            [(r["item"], r["request_id"]) for r in forge.records("question")],
            [("intake:5:Q1", "R001"), ("intake:5:Q1+", "R002")],
        )
        forge.comment(SUMMARY)
        self.assertIsInstance(forge.step(), Blocked)
        self.assertEqual(forge.labels(), [])


class TestApprovals(HolderCase):
    def test_ready_for_dev_when_every_condition_holds(self):
        forge = self.forge(answered("Red."))
        forge.ask_on_thread("T1", ONE)
        forge.step()
        forge.resolve("T1")
        forge.step()
        self.assertIn(READY, forge.labels())
        (gate,) = forge.records("gate")
        self.assertEqual((gate["gate"], gate["source"]),
                         ("ready-for-dev", "holder_workflow_approval"))  # fmt: skip
        self.assertEqual(gate["rests_on"], {"thread:101:T1": "client_answer"})

    def test_no_approval_over_an_unresolved_decision(self):
        # no request allowed: the unresolved decision alone has to stop the holder
        dialogue = self.dialogue(not_defined(), recommendation_requests_per_question=0)
        forge = Forge(self.tmp / "forge", dialogue)
        forge.ask_on_thread("T1", NONE)
        forge.step()
        self.assertEqual(forge.records("question")[0]["decision"], "unresolved")
        forge.resolve("T1")  # the candidate resolves threads itself
        self.assertIsInstance(forge.step(), Blocked)
        self.assertNotIn(READY, forge.labels())

    def test_no_approval_while_a_recommendation_is_awaited(self):
        forge = self.forge(not_defined())
        forge.ask_on_thread("T1", NONE)
        forge.step()
        forge.resolve("T1")
        self.assertIsInstance(forge.step(), Blocked)
        self.assertNotIn(READY, forge.labels())
        self.assertEqual(forge.records("gate"), [])

    def test_a_client_answer_does_not_settle_the_request(self):
        lid = "**[em] · follow-up**\n\nIs the lid on?"
        for n, text in enumerate((lid, lid + "\n\nRecommended option: blue")):
            with self.subTest(text):
                replies = [*not_defined(), *answered("The lid is on.")]
                forge = Forge(self.tmp / f"forge {n}", self.dialogue(replies, name=f"d{n}"))
                for body in (NONE, text):
                    forge.ask_on_thread("T1", body)
                    forge.step()
                self.assertEqual(forge.records("question")[-1]["decision"], "client_answer")
                forge.resolve("T1")
                self.assertIsInstance(forge.step(), Blocked)
                self.assertNotIn(READY, forge.labels())
                # the report can count the block
                self.assertEqual(forge.holder.awaited(), ["R001"])
                # a reply that is the recommendation alone, by its id, does
                forge.edit(lambda s: s["prs"]["101"]["threads"][0].update(isResolved=False))
                forge.ask_on_thread("T1", TITLE + LINE)
                forge.step()
                forge.resolve("T1")
                forge.step()
                self.assertIn(READY, forge.labels())

    def test_a_whole_question_delegated_after_the_request_does_not_settle_it(self):
        forge = self.forge(not_defined() * 2)
        for text in (NONE, ONE):
            forge.ask_on_thread("T1", text)
            forge.step()
        self.assertEqual(forge.records("question")[-1]["decision"], "delegated_recommendation")
        forge.resolve("T1")
        self.assertIsInstance(forge.step(), Blocked)
        self.assertNotIn(READY, forge.labels())

    def test_ready_for_dev_waits_for_the_request_whatever_came_between(self):
        # the sequence of the review of PR #481 at 49bfe1e
        forge = self.forge([*not_defined(), *answered("The lid is on."), *not_defined()])
        for text in (NONE, "**[em] · follow-up**\n\nIs the lid on?", SIZE):
            forge.ask_on_thread("T1", text)
            forge.step()
        self.assertEqual(
            [r["decision"] for r in forge.records("question")],
            ["recommendation_requested", "client_answer", "delegated_recommendation"],
        )
        forge.resolve("T1")
        self.assertIsInstance(forge.step(), Blocked)
        self.assertNotIn(READY, forge.labels())
        # the reply the request asked for settles it
        forge.edit(lambda s: s["prs"]["101"]["threads"][0].update(isResolved=False))
        forge.ask_on_thread("T1", "**[em] · follow-up**\n\n" + LINE)
        forge.step()
        forge.resolve("T1")
        forge.step()
        self.assertIn(READY, forge.labels())

    def test_ready_for_spec_waits_for_the_request_whatever_came_between(self):
        ask = "**[intake]**\n\n**Q1 · Colour**\n\n%s"
        replies = [*not_defined(), *answered("The lid is on."), *not_defined()]
        forge = self.forge(replies, labels=(), comments=[ask % "Red or blue?"])
        forge.step()
        for text in (ask % "Is the lid on?", "**[intake]**\n\n" + SIZE.replace("[em] · ", "")):
            forge.comment(text)
            forge.step()
        self.assertEqual(
            [(r["decision"], r["item"]) for r in forge.records("question")],
            [
                ("recommendation_requested", "intake:5:Q1"),
                ("client_answer", "intake:5:Q1"),
                ("delegated_recommendation", "intake:5:Q1"),
            ],
        )
        forge.comment(SUMMARY)
        self.assertIsInstance(forge.step(), Blocked)
        self.assertEqual(forge.labels(), [])
        forge.comment(ask % LINE)
        forge.step()
        forge.comment(SUMMARY)
        forge.step()
        self.assertEqual(forge.labels(), ["status: ready-for-spec"])

    def test_no_ready_for_spec_while_a_recommendation_is_awaited(self):
        forge = self.forge([*answered("Blue."), *not_defined()], labels=(), comments=[INTAKE])
        forge.step()
        forge.comment(SUMMARY)
        self.assertIsInstance(forge.step(), Blocked)
        self.assertEqual(forge.labels(), [])

    def test_ready_for_spec_after_the_summary(self):
        forge = self.forge([*answered("Blue."), *answered("On.")], labels=(), comments=[INTAKE])
        forge.step()
        forge.comment(SUMMARY)
        forge.step()
        self.assertEqual(forge.labels(), ["status: ready-for-spec"])

    def test_a_contract_conflict_is_posted_nowhere_and_approves_nothing(self):
        forge = self.forge(CONFLICT)
        forge.ask_on_thread("T1", ONE)
        self.assertIsInstance(forge.step(), Blocked)
        self.assertEqual(forge.replies("T1"), [])
        forge.resolve("T1")
        self.assertIsInstance(forge.step(), Blocked)
        self.assertNotIn(READY, forge.labels())

    def test_an_acceptance_written_on_the_forge_is_not_a_decision(self):
        forge = self.forge(not_defined())
        forge.ask_on_thread("T1", NONE)
        forge.step()
        forge.ask_on_thread("T1", "(b) — I accept your recommended option.")
        forge.resolve("T1")
        self.assertIsInstance(forge.step(), Blocked)
        self.assertNotIn(READY, forge.labels())

    def test_the_holder_never_merges(self):
        forge = self.forge([], labels=["track: spec", "status: in-user-review"])
        self.assertIsInstance(forge.step(), Blocked)
        self.assertEqual(forge.state()["prs"]["101"]["state"], "OPEN")


class TestGates(HolderCase):
    """Both gates, over requests settled one by one. `say(n, text)` is the
    loop's message on question `n`; `approved` asks for the gate."""

    BLUE, LARGE = LINE, "Recommended option [R002]: large"

    def spec(self, replies):
        forge = Forge(self.tmp / "forge spec", self.dialogue(replies, name="spec"), labels=())

        def say(n, text):
            forge.comment(f"**[intake]**\n\n**Q{n} · Question {n}**\n\n{text}")
            forge.step()

        def approved():
            forge.comment(SUMMARY)
            forge.step()
            return forge.labels() == ["status: ready-for-spec"]

        return forge, say, approved

    def dev(self, replies):
        forge = Forge(self.tmp / "forge dev", self.dialogue(replies, name="dev"))

        def resolved(value):
            forge.edit(lambda s: [t.update(isResolved=value) for t in s["prs"]["101"]["threads"]])

        def say(n, text):
            resolved(False)
            forge.ask_on_thread(f"T{n}", f"**[em] · Q{n} · Question {n}**\n\n{text}")
            forge.step()

        def approved():
            resolved(True)
            forge.step()
            return READY in forge.labels()

        return forge, say, approved

    def both(self, replies, first, steps):
        """`first` is said with no gate asked for; then each step's message,
        the open requests after it, and whether the gate is granted."""
        for gate in (self.spec, self.dev):
            forge, say, approved = gate(replies)
            for message in first:
                say(*message)
            for message, awaited, granted in steps:
                with self.subTest(gate.__name__, message=message):
                    say(*message)
                    self.assertEqual(forge.holder.awaited(), awaited)
                    self.assertIs(approved(), granted)
                    self.assertEqual(bool(forge.records("gate")), granted)

    def test_a_gate_waits_for_every_request_by_its_id(self):
        self.both(
            not_defined() * 2,
            [(1, "Which colour?"), (2, "Which size?")],
            [((2, self.LARGE), ["R001"], False), ((1, self.BLUE), [], True)],
        )

    def test_a_reply_that_settles_nothing_opens_no_gate(self):
        self.both(
            not_defined(),
            [(1, "Which colour?")],
            [
                ((1, self.LARGE), ["R001"], False),
                ((1, "Recommended option: blue"), ["R001"], False),
                ((1, f"{self.BLUE}\n{self.LARGE}"), ["R001"], False),
                ((1, self.BLUE), [], True),
            ],
        )

    def test_an_ambiguous_reply_opens_no_gate_for_good(self):
        self.both(
            not_defined(),
            [(1, "Which colour?")],
            [
                ((1, f"{self.BLUE}\n{self.BLUE.replace('blue', 'red')}"), ["R001"], False),
                ((1, self.BLUE), ["R001"], False),
            ],
        )

    def test_a_replay_opens_no_gate(self):
        self.both(
            not_defined() * 2,
            [(1, "Which colour?"), (2, "Which size?"), (1, self.BLUE)],
            [((1, self.BLUE), ["R002"], False), ((2, self.LARGE), [], True)],
        )

    def test_a_replay_blocks_nothing_once_every_request_is_settled(self):
        red = self.BLUE.replace("blue", "red")
        self.both(
            not_defined(),
            [(1, "Which colour?"), (1, self.BLUE), (1, self.BLUE)],
            [((1, red), [], True)],
        )


class TestStop(HolderCase):
    """Once an item ends the run, the holder posts that item's notice and makes
    no other move: not in the same step, and not after a restart."""

    NOTICE = "Open.\n\n" + decision_policy.UNRESOLVED

    def stopping(self, replies=(), **kw):
        """A forge whose first undecided item is unresolved at once."""
        dialogue = self.dialogue(
            [*not_defined("Open."), *replies], recommendation_requests_per_question=0
        )
        return Forge(self.tmp / "forge", dialogue, **kw)

    def crash_before_the_post(self, forge):
        def crash(*args):
            raise KeyboardInterrupt

        forge.holder._gh = crash
        with self.assertRaises(KeyboardInterrupt):
            forge.step()
        del forge.holder._gh

    def cr_comment(self, forge, body):
        comment = {"id": 801, "author": "agent", "body": body, "createdAt": "2026-12-16T09:00:00Z"}
        forge.edit(lambda s: s["prs"]["101"]["comments"].append(comment))

    def cr_replies(self, forge):
        comments = forge.state()["prs"]["101"]["comments"]
        return [c["body"] for c in comments if not c["body"].startswith("**[")]

    def test_no_other_item_is_asked_in_the_step_that_ends_the_run(self):
        forge = self.stopping(answered("On."))
        forge.ask_on_thread("T1", NONE)
        forge.ask_on_thread("T2", ONE.replace("Q1", "Q2"))
        self.cr_comment(forge, ASK + ONE)
        for _ in range(2):
            self.assertIsInstance(forge.step(), Blocked)
            self.assertEqual(forge.replies("T1"), [self.NOTICE])
            self.assertEqual((forge.replies("T2"), self.cr_replies(forge)), ([], []))
            self.assertEqual((self.calls(), len(forge.records("asking"))), (2, 1))

    def test_a_stop_in_an_intake_comment_posts_its_notice_and_asks_no_more(self):
        intake = INTAKE.replace(" ← ✅ recommended", "")
        forge = self.stopping(answered("On."), labels=(), comments=[intake])
        for _ in range(2):
            self.assertIsInstance(forge.step(), Blocked)
            posted = [c["body"] for c in forge.state()["issues"]["5"]["comments"][1:]]
            self.assertEqual(posted, ["Q1: " + self.NOTICE])
            self.assertEqual((self.calls(), len(forge.records("asking"))), (2, 1))

    def test_a_stopped_run_does_not_ask_for_the_intake_summary(self):
        forge = self.stopping(labels=(), comments=[ONE_INTAKE])
        forge.step()
        forge.comment("**[intake]**\n\nNothing else to ask.")
        self.assertIsInstance(forge.step(), Blocked)
        self.assertEqual(len(forge.state()["issues"]["5"]["comments"]), 3)
        self.assertEqual(forge.records("gate"), [])

    def test_a_stop_on_the_conversation_posts_its_notice(self):
        forge = self.stopping()
        self.cr_comment(forge, ASK + NONE)
        for _ in range(2):
            self.assertIsInstance(forge.step(), Blocked)
            self.assertEqual(self.cr_replies(forge), [self.NOTICE])

    def test_the_notice_is_posted_after_a_crash_and_nothing_else_is(self):
        for channel in ("thread", "cr-comment", "intake"):
            with self.subTest(channel):
                dialogue = self.dialogue(
                    not_defined("Open."), name=channel, recommendation_requests_per_question=0
                )
                intake = channel == "intake"
                kw = {"labels": (), "comments": [ONE_INTAKE]} if intake else {}
                forge = Forge(self.tmp / f"forge {channel}", dialogue, **kw)
                if channel == "thread":
                    forge.ask_on_thread("T0", ONE)
                    forge.resolve("T0")
                    forge.ask_on_thread("T1", NONE)
                elif channel == "cr-comment":
                    self.cr_comment(forge, ASK + NONE)
                self.crash_before_the_post(forge)
                if not intake:  # a new question that comes before the stopped item
                    forge.edit(
                        lambda s: s["prs"]["101"]["threads"].insert(
                            0,
                            {
                                "id": "T9",
                                "isResolved": False,
                                "comments": [{"databaseId": 1, "author": "agent", "body": ONE}],
                            },
                        )
                    )
                for _ in range(2):
                    self.assertIsInstance(forge.step(), Blocked)
                    got = {
                        "thread": lambda: forge.replies("T1"),
                        "cr-comment": lambda: self.cr_replies(forge),
                        "intake": lambda: [
                            c["body"] for c in forge.state()["issues"]["5"]["comments"][1:]
                        ],
                    }[channel]()
                    self.assertEqual(got, ["Q1: " * intake + self.NOTICE])
                    self.assertEqual(len(forge.records("asking")), 1)

    def test_a_terminal_error_stops_the_step_too(self):
        forge = self.forge([*CONFLICT, *answered("On.")])
        forge.ask_on_thread("T1", ONE)
        forge.ask_on_thread("T2", ONE.replace("Q1", "Q2"))
        for _ in range(2):
            self.assertIsInstance(forge.step(), Blocked)
            self.assertEqual((forge.replies("T1"), forge.replies("T2")), ([], []))
            self.assertEqual((self.calls(), len(forge.records("asking"))), (len(CONFLICT), 1))

    def test_no_gate_in_the_step_that_ends_the_run(self):
        # the gate's conditions hold as soon as the item is answered: the
        # conversation is no thread, and no thread is open
        forge = self.stopping()
        self.cr_comment(forge, ASK + NONE)
        self.assertIsInstance(forge.step(), Blocked)
        self.assertNotIn(READY, forge.labels())
        # the write itself is refused, whoever asks for it
        with self.assertRaises(Blocked):
            forge.holder._gh("issue", "edit", "5", "--add-label", READY)
        self.assertNotIn(READY, forge.labels())


if __name__ == "__main__":
    unittest.main()
