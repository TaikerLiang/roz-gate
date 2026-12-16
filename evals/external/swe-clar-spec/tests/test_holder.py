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
from forge import Forge  # noqa: E402
from holder import Blocked, hil  # noqa: E402
from scripted import CONFLICT, Case, answered, draft, not_defined, revise  # noqa: E402

TITLE = "**[em] · Q1 · Colour**\n\n"
ONE = TITLE + "Which colour?\n- (a) red\n- (b) blue ← ✅ recommended"
NONE = TITLE + "Which colour?\n- (a) red\n- (b) blue"
READY = "status: ready-for-dev"
INTAKE = (
    "**[intake]**\n\n**Q1 · Colour**\n- (a) red\n- (b) blue ← ✅ recommended\n\n"
    "**Q2 · Lid**\n- (a) on\n- (b) off"
)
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
        forge = self.forge([*not_defined("Open."), *not_defined("Still open.")])
        forge.ask_on_thread("T1", NONE)
        forge.step()
        self.assertIn("Which one option do you recommend?", forge.replies("T1")[0])
        forge.ask_on_thread("T1", ONE)
        forge.step()
        self.assertEqual(
            forge.replies("T1")[1], "Still open.\n\n(b) — I accept your recommended option."
        )
        forge.resolve("T1")
        forge.step()
        self.assertIn(READY, forge.labels())

    def test_a_second_miss_leaves_the_item_unresolved_and_stops_the_holder(self):
        forge = self.forge([*not_defined(), *not_defined(), *answered("On.")])
        for _ in range(2):
            forge.ask_on_thread("T1", NONE)
            forge.step()
        self.assertEqual(forge.records("question")[-1]["decision"], "unresolved")
        self.assertEqual(len(forge.replies("T1")), 2)
        forge.ask_on_thread("T2", ONE.replace("Q1", "Q2"))
        self.assertIsInstance(forge.step(), Blocked)
        self.assertEqual(self.calls(), 4)

    def test_a_question_id_used_twice_in_one_comment_is_two_items(self):
        twice = "**[intake]**\n\n**Q1 · Lid**\n- (a) on\n- (b) off\n\n**Q1 · Colour**\n"
        twice += "- (a) red\n- (b) blue ← ✅ recommended"
        forge = self.forge(not_defined() * 2, labels=(), comments=[twice])
        forge.step()
        self.assertEqual(
            [r["decision"] for r in forge.records("question")],
            ["recommendation_requested", "delegated_recommendation"],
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
                replies = [*not_defined(), *answered("The lid is on."), *not_defined()]
                forge = Forge(self.tmp / f"forge {n}", self.dialogue(replies, name=f"d{n}"))
                for body in (NONE, text):
                    forge.ask_on_thread("T1", body)
                    forge.step()
                self.assertEqual(forge.records("question")[-1]["decision"], "client_answer")
                forge.resolve("T1")
                self.assertIsInstance(forge.step(), Blocked)
                self.assertNotIn(READY, forge.labels())
                # a recommendation given later on the thread does
                forge.edit(lambda s: s["prs"]["101"]["threads"][0].update(isResolved=False))
                forge.ask_on_thread("T1", ONE)
                forge.step()
                forge.resolve("T1")
                forge.step()
                self.assertIn(READY, forge.labels())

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


if __name__ == "__main__":
    unittest.main()
