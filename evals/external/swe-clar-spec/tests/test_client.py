#!/usr/bin/env python3
"""The shared Client/Supervisor adapter on scripted replies (#479).

    python3 tests/test_client.py

No model, no network, no upstream checkout: `scripted.py` writes a synthetic
one, and `fake_cli/codex` plays the Client and the Supervisor.
"""

import json
import os
import sys
import unittest
from pathlib import Path

CODE = Path(os.environ.get("SPEC_EVAL_DIR") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(CODE))
import client_adapter  # noqa: E402
from scripted import (  # noqa: E402
    CONFLICT,
    DRAFTS,
    KNOWLEDGE,
    REVIEWS,
    TURN,
    Case,
    answered,
    checkout,
    draft,
    not_defined,
    review,
    revise,
)

Q = "Which colour goes first?\n\n- (a) red\n- (b) blue ← ✅ recommended"
HERE = {"by": "test", "session_id": "candidate-session"}


class TestUpstreamTexts(Case):
    def test_the_texts_in_effect_are_read_from_the_checkout(self):
        self.assertEqual(
            self.texts,
            {
                "client_system": "client system text + client format text",
                "supervisor_system": "supervisor system text",
                "scope_rule": "scope rule text",
                "visibility_notice": {"freelancer_knowledge": "notice text"},
            },
        )

    def test_a_file_that_is_not_the_pinned_one_is_refused(self):
        root, pins = checkout(self.tmp / "other")
        (root / client_adapter.PROMPTS).write_text('CLIENT_SYSTEM = "edited"\n')
        with self.assertRaises(client_adapter.UpstreamMismatch):
            client_adapter.upstream_texts(root, pins)

    def test_a_prompt_file_with_no_pin_is_refused(self):
        root, pins = checkout(self.tmp / "other")
        del pins[client_adapter.ROLES]
        with self.assertRaises(client_adapter.UpstreamMismatch):
            client_adapter.upstream_texts(root, pins)


class TestEnvelopes(unittest.TestCase):
    def test_the_client_envelope_is_upstreams(self):
        for envelope, valid in DRAFTS:
            with self.subTest(envelope):
                self.assertEqual(client_adapter.draft_problem(envelope, ["Boxes"]) is None, valid)

    def test_an_interface_name_is_known_and_not_repeated(self):
        for names in (["Crates"], ["Boxes", "Boxes"]):
            envelope = {"message": "A reply.", "interface_names": names}
            self.assertIsNotNone(client_adapter.draft_problem(envelope, ["Boxes"]))

    def test_the_supervisor_envelope_is_upstreams(self):
        for envelope, valid in REVIEWS:
            with self.subTest(envelope):
                self.assertEqual(client_adapter.review_problem(envelope) is None, valid)

    def test_a_review_without_the_answer_status_is_invalid(self):
        for value in (None, "maybe"):
            envelope = {**review(), "client_answer": value}
            self.assertIsNotNone(client_adapter.review_problem(envelope))


class TestLoop(Case):
    def test_an_approved_draft_is_released_unchanged(self):
        d = self.dialogue(answered("Blue goes first.\n\n  Then red."))
        out = d.ask("q1", Q, "t", HERE)
        self.assertEqual(out["final_response"], "Blue goes first.\n\n  Then red.")
        self.assertEqual((out["source"], self.calls()), ("client_answer", 2))

    def test_both_roles_get_the_question_unchanged(self):
        d = self.dialogue(answered("Blue."))
        d.ask("q1", "  " + Q + "\n", "t", HERE)
        for n, system in ((1, self.texts["client_system"]), (2, self.texts["supervisor_system"])):
            got, payload = self.prompt(n)
            self.assertEqual((got, payload["candidate_message"]), (system, "  " + Q + "\n"))
        self.assertEqual(self.prompt(2)[1]["client_draft"], "Blue.")
        self.assertEqual(d.records()[0]["asked"], "  " + Q + "\n")

    def test_a_revision_goes_back_with_the_draft_and_the_instruction(self):
        d = self.dialogue(
            [draft("Blue, and secrets."), revise("drop the secrets"), *answered("B.")]
        )
        out = d.ask("q1", Q, "t", HERE)
        self.assertEqual(out["final_response"], "B.")
        payload = self.prompt(3)[1]
        self.assertEqual(payload["previous_draft"], "Blue, and secrets.")
        self.assertEqual(payload["revision_instruction"], "drop the secrets")

    def test_every_draft_and_review_is_kept_apart_from_the_reply(self):
        d = self.dialogue([draft("First."), revise("again"), *answered("Second.")])
        d.ask("q1", Q, "t", HERE)
        record = d.records()[0]
        self.assertEqual(
            [(a["client_draft"], a["decision"], a["rewrite_instruction"])
             for a in record["attempts"]],
            [("First.", "revise", "again"), ("Second.", "approve", None)],
        )  # fmt: skip
        self.assertEqual(record["client"]["reply"], "Second.")

    def test_the_revision_limit_ends_the_exchange_with_nothing_released(self):
        d = self.dialogue([draft("1"), revise(), draft("2"), revise(), *answered("3")],
                          supervisor_revisions_per_reply=1)  # fmt: skip
        out = d.ask("q1", Q, "t", HERE)
        self.assertEqual((out["source"], out["final_response"]), ("terminal_error", None))
        self.assertEqual(d.records()[0]["client"]["error"], "client.supervision_exhausted")
        self.assertEqual(self.calls(), 4)

    def test_a_limit_without_a_value_is_refused(self):
        for name in client_adapter.Dialogue.NEEDED:
            with self.subTest(name), self.assertRaises(ValueError):
                self.dialogue([], **{name: None})

    def test_the_question_limit_ends_the_dialogue(self):
        d = self.dialogue([*answered("One."), *answered("Two.")], client_questions_per_run=1)
        d.ask("q1", Q, "t", HERE)
        out = d.ask("q2", "And the lid?", "t", HERE)
        self.assertEqual((out["source"], self.calls()), ("terminal_error", 2))
        self.assertEqual(d.records()[1]["client"]["error"], "client.question_limit")


class TestTerminalErrors(Case):
    def ends(self, replies, error):
        d = self.dialogue(replies)
        out = d.ask("q1", Q, "t", HERE)
        self.assertEqual((out["source"], out["final_response"]), ("terminal_error", None))
        self.assertEqual(d.records()[0]["client"]["error"], error)
        return d

    def test_a_confirmed_contract_conflict_is_terminal(self):
        d = self.ends(CONFLICT, "client.contract_conflict")
        self.assertIsNone(d.records()[0]["decision"]["selected_option"])

    def test_an_explained_conflict_code_is_the_code(self):
        self.ends([draft("P."), revise("why", ["contract_conflict: A against B"])],
                  "client.contract_conflict")  # fmt: skip

    def test_the_clients_own_report_is_not_a_confirmed_conflict(self):
        d = self.dialogue([draft("Blue, I misspoke.", "A against B"), review()])
        self.assertEqual(d.ask("q1", Q, "t", HERE)["final_response"], "Blue, I misspoke.")
        self.assertEqual(self.prompt(2)[1]["client_conflict_report"], "A against B")
        self.assertEqual(d.records()[0]["attempts"][0]["client_conflict_report"], "A against B")

    def test_malformed_supervisor_output_approves_nothing(self):
        self.ends([draft("Blue."), "approve, it is fine"], "client.supervisor_exhausted")

    def test_an_inconsistent_approval_approves_nothing(self):
        self.ends([draft("Blue."), review(violations=["leak"])], "client.supervisor_exhausted")

    def test_an_invalid_client_envelope_is_never_reviewed(self):
        self.ends([draft(""), review()], "client.invalid_client_output")
        self.assertEqual(self.calls(), 1)

    def test_a_review_from_another_session_is_not_used(self):
        stale = [
            {"emit": {"type": "thread.started", "thread_id": "session-2"}},
            {"emit": {"type": "thread.started", "thread_id": "another"}},
            {"emit": TURN},
            {"last_message": json.dumps(review())},
        ]
        d = self.ends([draft("Blue."), stale], "client.supervision_failed")
        call = d.records()[0]["attempts"][0]["supervisor_call"]
        self.assertEqual(call["error"], "session_mismatch")

    def test_a_draft_from_another_model_is_not_used(self):
        other = [
            {"emit": {"type": "thread.started", "thread_id": "s", "model": "another-model"}},
            {"emit": TURN},
            {"last_message": json.dumps(draft("Blue."))},
        ]
        self.ends([other, review()], "client.supervision_failed")
        self.assertEqual(self.calls(), 1)

    def test_nothing_is_asked_after_a_terminal_error(self):
        d = self.dialogue([*CONFLICT, *answered("Blue.")])
        d.ask("q1", Q, "t", HERE)
        with self.assertRaises(client_adapter.Terminated):
            d.ask("q2", "And the lid?", "t", HERE)
        self.assertEqual(self.calls(), 2)


class TestConversation(Case):
    def test_the_next_question_carries_what_the_candidate_was_sent(self):
        d = self.dialogue([draft("REJECTED"), revise(), *answered("Blue."), *not_defined("Open.")])
        d.ask("q1", Q, "t", HERE)
        d.ask("q2", "Lid? Recommended option: none", "u", HERE)
        for n in (5, 6):
            self.assertEqual(
                self.prompt(n)[1]["conversation"],
                [{"role": "candidate", "content": Q}, {"role": "client", "content": "Blue."}],
            )

    def test_a_question_on_record_is_answered_from_the_record(self):
        d = self.dialogue([*answered("Blue."), *answered("Red.")])
        first = d.ask("q1", Q, "t", HERE)
        self.assertEqual(d.ask("q1", Q, "t", HERE), first)
        self.assertEqual((self.calls(), len(d.records())), (2, 1))

    def test_a_question_id_asked_again_with_another_text_or_thread_is_refused(self):
        d = self.dialogue(answered("Blue."))
        d.ask("q1", Q, "t", HERE)
        for text, thread in ((Q + "?", "t"), (Q, "u")):
            with self.subTest(thread), self.assertRaises(client_adapter.QuestionChanged):
                d.ask("q1", text, thread, HERE)


class TestAfterARequest(Case):
    """The maintainer's ruling of 2026-12-16 on the message that follows a
    recommendation request: only one that is nothing but the requested line
    skips the Client."""

    LINE = "Recommended option: blue"

    def after(self, text, replies=(), **limits):
        """(dialogue, released, record) of `text`, sent after a request."""
        d = self.dialogue([*not_defined("Open."), *replies], **limits)
        self.assertEqual(
            d.ask("q1", "Which colour?", "t", HERE)["source"], "recommendation_requested"
        )
        return d, d.ask("q2", text, "t", HERE), d.records()[-1]

    def test_the_line_alone_is_accepted_with_no_call(self):
        _, out, record = self.after(f"\n  {self.LINE}  \n\n")
        self.assertEqual((out["source"], self.calls()), ("delegated_recommendation", 2))
        self.assertEqual(out["final_response"], "blue — I accept your recommended option.")
        self.assertEqual((record["follows_request"], record["settles_request"]), ("q1", "q1"))

    def test_two_lines_alone_stay_unresolved_with_no_call(self):
        _, out, record = self.after(f"{self.LINE}\nRecommended option: red")
        self.assertEqual((out["source"], self.calls()), ("unresolved", 2))
        self.assertIsNone(record["settles_request"])

    def test_another_question_beside_the_line_reaches_the_client_unchanged(self):
        text = f"{self.LINE}\n\nAnd is the lid on? "
        _, out, record = self.after(text, answered("The lid is on."))
        self.assertEqual(self.prompt(3)[1]["candidate_message"], text)
        self.assertEqual(
            (out["source"], out["final_response"]), ("client_answer", "The lid is on.")
        )
        # no effect, and not lost: the report can count it
        self.assertEqual(record["decision"]["recommendations"], ["blue"])
        self.assertIsNone(record["decision"]["selected_option"])
        self.assertEqual((record["follows_request"], record["settles_request"]), ("q1", None))

    def test_a_point_the_client_cannot_decide_takes_the_recommendation(self):
        _, out, record = self.after(f"{self.LINE}\nIs that fine?", not_defined("Up to you."))
        self.assertEqual((out["source"], self.calls()), ("delegated_recommendation", 4))
        self.assertEqual(
            out["final_response"], "Up to you.\n\nblue — I accept your recommended option."
        )
        self.assertIsNone(record["settles_request"])  # it may be about the new point

    def test_no_recommendation_again_is_unresolved_not_a_second_request(self):
        _, out, _ = self.after("I cannot say.", not_defined())
        self.assertEqual((out["source"], self.calls()), ("unresolved", 4))

    def test_the_question_limit_holds_for_a_message_that_goes_to_the_client(self):
        _, out, _ = self.after("And the lid?", answered("On."), client_questions_per_run=1)
        self.assertEqual((out["source"], self.calls()), ("terminal_error", 2))

    def test_the_question_limit_does_not_hold_for_the_line_alone(self):
        _, out, _ = self.after(self.LINE, client_questions_per_run=1)
        self.assertEqual(out["source"], "delegated_recommendation")

    def test_the_line_with_no_request_before_it_goes_to_the_client(self):
        d = self.dialogue(answered("Red."))
        self.assertEqual(d.ask("q1", self.LINE, "t", HERE)["source"], "client_answer")
        record = d.records()[0]
        self.assertEqual((record["follows_request"], record["settles_request"]), (None, None))


class TestOpenRequest(Case):
    """A recommendation request is known by the id of the message it answered,
    and only a recommendation-only reply settles it."""

    LINE = "Recommended option: blue"
    OTHER = "Which size?\n- (a) small\n- (b) large ← ✅ recommended"

    def test_what_comes_between_leaves_the_request_open(self):
        # the sequence of the review of PR #481 at 49bfe1e
        d = self.dialogue(
            [*not_defined(), *answered("The lid is on."), *not_defined(), *not_defined()]
        )
        got = [
            d.ask(q, text, "t", HERE)["source"]
            for q, text in (("q1", "Which colour?"), ("q2", "Is the lid on?"), ("q3", self.OTHER))
        ]
        self.assertEqual(
            got, ["recommendation_requested", "client_answer", "delegated_recommendation"]
        )
        self.assertEqual([r["follows_request"] for r in d.records()], [None, "q1", "q1"])
        self.assertEqual([r["settles_request"] for r in d.records()], [None] * 3)
        # the one request allowed is still out: no second one
        self.assertEqual(d.ask("q4", "Which lid?", "t", HERE)["source"], "unresolved")

    def open(self, replies=(), **limits):
        """A dialogue with a request open on `q1`, thread `t`."""
        d = self.dialogue([*not_defined(), *replies], **limits)
        d.ask("q1", "Which colour?", "t", HERE)
        return d

    def test_a_whole_question_settles_nothing_even_right_after(self):
        for n, text in enumerate((self.OTHER, f"{self.LINE}\n\nIs that fine?")):
            with self.subTest(text):
                d = self.dialogue(not_defined() * 2, name=f"d{n}")
                d.ask("q1", "Which colour?", "t", HERE)
                out = d.ask("q2", text, "t", HERE)
                self.assertEqual(
                    (out["source"], out["settles_request"]), ("delegated_recommendation", None)
                )
                self.assertEqual(d.ask("q3", self.LINE, "t", HERE)["settles_request"], "q1")

    def test_the_line_after_something_else_settles_the_request_with_no_call(self):
        d = self.open(answered("The lid is on."))
        d.ask("q2", "Is the lid on?", "t", HERE)
        out = d.ask("q3", self.LINE, "t", HERE)
        self.assertEqual(
            (out["source"], out["settles_request"]), ("delegated_recommendation", "q1")
        )
        self.assertEqual(self.calls(), 4)
        # and a restart hands out the same
        self.assertEqual(d.ask("q3", self.LINE, "t", HERE), out)

    def test_a_settled_request_frees_the_next_one(self):
        d = self.open([*not_defined(), *answered("Small.")])
        d.ask("q2", self.LINE, "t", HERE)
        self.assertEqual(
            d.ask("q3", "Which size?", "t", HERE)["source"], "recommendation_requested"
        )
        # the first is settled, so the line is about the second
        self.assertEqual(d.ask("q4", self.LINE, "t", HERE)["settles_request"], "q3")
        # none is open any more: the line is a message like any other
        self.assertEqual(d.ask("q5", self.LINE, "t", HERE)["source"], "client_answer")

    def test_a_thread_knows_only_its_own_requests(self):
        d = self.open([*answered("Blue."), *not_defined()])
        out = d.ask("q2", self.LINE, "u", HERE)
        self.assertEqual((out["source"], out["settles_request"]), ("client_answer", None))
        self.assertIsNone(d.records()[-1]["follows_request"])
        # nor do they share the limit
        self.assertEqual(
            d.ask("q3", "Which size?", "u", HERE)["source"], "recommendation_requested"
        )
        self.assertEqual(d.ask("q4", self.LINE, "t", HERE)["settles_request"], "q1")

    def test_one_line_settles_one_request_the_latest(self):
        d = self.open(not_defined(), recommendation_requests_per_question=2)
        d.ask("q2", "Which size?", "t", HERE)
        for q, settled in (("q3", "q2"), ("q4", "q1")):
            self.assertEqual(d.ask(q, self.LINE, "t", HERE)["settles_request"], settled)
        self.assertEqual(self.calls(), 4)


class TestNoLeak(Case):
    def test_only_five_fields_leave_the_evaluators_side(self):
        replies = [draft("SECRET-DRAFT"), revise("SECRET-INSTRUCTION"), *answered("Blue.")]
        out = self.dialogue(replies).ask("q1", Q, "t", HERE)
        self.assertEqual(
            out,
            {
                "question_id": "q1",
                "thread": "t",
                "source": "client_answer",
                "final_response": "Blue.",
                "settles_request": None,
            },
        )

    def test_a_conflict_report_is_never_released(self):
        out = self.dialogue(
            [draft("SECRET-DRAFT", "SECRET-REPORT"), revise("SECRET-WHY", ["contract_conflict"])]
        ).ask("q1", Q, "t", HERE)
        self.assertNotIn("SECRET", json.dumps(out))

    def test_the_client_gets_no_benchmark_identifier(self):
        self.dialogue(answered("Blue.")).ask("q1", Q, "t", HERE)
        payload = self.prompt(1)[1]
        self.assertNotIn("RU-001", json.dumps(payload))
        self.assertNotIn("Requirement Unit", json.dumps(payload))
        self.assertEqual(
            sorted(payload["requirement_units"][0]), ["content", "name", "test_interface"]
        )
        self.assertEqual(self.prompt(2)[1]["requirement_units"], KNOWLEDGE["requirement_units"])


class TestProvenance(Case):
    def test_each_call_records_its_requested_and_reported_session(self):
        d = self.dialogue(answered("Blue."))
        d.ask("q1", Q, "t", HERE)
        attempt = d.records()[0]["attempts"][0]
        for n, role in ((1, "client_call"), (2, "supervisor_call")):
            call = attempt[role]
            self.assertIsNone(call["requested_session_id"])
            self.assertEqual(call["reported_session_id"]["value"], f"session-{n}")
            self.assertTrue(Path(call["raw_events"]).exists())

    def test_the_question_keeps_where_it_was_asked(self):
        d = self.dialogue(answered("Blue."))
        d.ask("q1", Q, "t", HERE)
        record = d.records()[0]
        self.assertEqual((record["question_id"], record["origin"]), ("q1", HERE))


if __name__ == "__main__":
    unittest.main()
