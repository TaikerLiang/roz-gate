#!/usr/bin/env python3
"""The shared Client/Supervisor adapter on scripted replies (#479).

    python3 tests/test_client.py

No model, no network, no upstream checkout: `scripted.py` writes a synthetic
one, and `fake_cli/codex` plays the Client and the Supervisor.
"""

import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

CODE = Path(os.environ.get("SPEC_EVAL_DIR") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(CODE))
import cli_codex  # noqa: E402
import client_adapter  # noqa: E402
import decision_policy  # noqa: E402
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


class Clock:
    """Stands where `time` does in the adapter: each reading is the next value."""

    def __init__(self, *readings):
        self.readings = list(readings)

    def monotonic(self):
        return self.readings.pop(0)


class TestRunLimit(Case):
    def test_no_call_starts_after_the_runs_limit(self):
        d = self.dialogue(answered("Blue."))
        d.deadline = time.monotonic() - 1
        with self.assertRaises(client_adapter.OutOfTime):
            d.ask("Q1", "Which colour?", "t", {})
        self.assertEqual((self.calls(), d.records()), (0, []))

    def test_a_supervisor_is_not_started_after_the_limit_and_nothing_is_logged(self):
        d = self.dialogue(answered("Blue."))
        d.deadline = 10
        with mock.patch.object(client_adapter, "time", Clock(0, 100)):
            with self.assertRaises(client_adapter.OutOfTime):
                d.ask("Q1", "Which colour?", "t", {})
        self.assertEqual(self.calls(), 1)  # the Client's; no Supervisor
        self.assertEqual(d.records(), [])
        self.assertTrue((d.dir / "raw" / "001-01-client.jsonl").is_file())

    def test_an_exchange_the_limit_stops_between_two_calls_is_kept_apart(self):
        d = self.dialogue(answered("Blue."))
        d.deadline = 10
        with mock.patch.object(client_adapter, "time", Clock(0, 100)):
            with self.assertRaises(client_adapter.OutOfTime):
                d.ask("Q1", "Which colour?", "t", HERE)
        (cut,) = d.partial()
        (attempt,) = cut.pop("attempts")
        self.assertEqual(
            cut,
            {
                "question_id": "Q1",
                "thread": "t",
                "origin": HERE,
                "asked": "Which colour?",
                "ended": "run_wall_seconds",
            },
        )
        self.assertEqual(attempt["client_draft"], "Blue.")
        self.assertIsNone(attempt["client_call"]["error"])
        self.assertNotIn("supervisor_call", attempt)
        self.assertEqual(d.records(), [])  # no exchange: nothing numbers or answers from it

    def test_a_partial_exchange_never_holds_a_call_that_failed(self):
        # a revision, then the limit before the second draft: the attempt kept
        # is two calls that returned; a call that fails ends the exchange as a
        # record (below), so it is never one of these
        d = self.dialogue([draft("A."), revise(), *answered("Blue.")])
        d.deadline = 10
        with mock.patch.object(client_adapter, "time", Clock(0, 0, 100)):
            with self.assertRaises(client_adapter.OutOfTime):
                d.ask("Q1", "Which colour?", "t", HERE)
        (cut,) = d.partial()
        names = ("client_call", "supervisor_call")
        calls = [a[k] for a in cut["attempts"] for k in names if k in a]
        self.assertEqual([c["error"] for c in calls], [None, None])
        self.assertEqual(len(cut["attempts"]), 2)  # the second never got its call
        self.assertEqual(self.calls(), 2)

    def test_a_dialogue_nothing_stopped_has_no_partial_exchange(self):
        d = self.dialogue(answered("Blue."))
        d.ask("Q1", "Which colour?", "t", HERE)
        self.assertEqual(d.partial(), [])
        self.assertFalse(d.cut.exists())

    def test_a_call_gets_the_time_that_is_left_when_that_is_less(self):
        slow = [{"sleep": 20}]
        d = self.dialogue([slow], process_timeout_seconds=60)
        d.deadline = time.monotonic() + 1
        started = time.monotonic()
        out = d.ask("Q1", "Which colour?", "t", {})
        self.assertLess(time.monotonic() - started, 15)
        self.assertEqual(out["source"], "terminal_error")
        self.assertEqual(d.records()[0]["attempts"][0]["client_call"]["error"], "timeout")
        self.assertEqual(d.partial(), [])  # a call that failed: a record, never partial

    def test_a_call_keeps_its_own_limit_when_more_is_left(self):
        d = self.dialogue([[{"sleep": 20}]], process_timeout_seconds=1)
        d.deadline = time.monotonic() + 600
        started = time.monotonic()
        d.ask("Q1", "Which colour?", "t", {})
        self.assertLess(time.monotonic() - started, 15)

    def test_with_no_run_limit_a_call_has_its_own(self):
        d = self.dialogue(answered("Blue."))
        self.assertIsNone(d.deadline)
        self.assertEqual(d.ask("Q1", "Which colour?", "t", {})["source"], "client_answer")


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


class TestRequests(Case):
    """The maintainer's ruling of 2026-12-18: a recommendation request has an
    id, and only a message that is nothing but the line naming it settles it."""

    LINE = "Recommended option [R001]: blue"
    OTHER = "Which size?\n- (a) small\n- (b) large ← ✅ recommended"

    def open(self, replies=(), name="dialogue", **limits):
        """A dialogue with R001 open, asked as `q1` on thread `t`."""
        d = self.dialogue([*not_defined("Open."), *replies], name=name, **limits)
        out = d.ask("q1", "Which colour?", "t", HERE)
        self.assertEqual((out["source"], out["request_id"]), ("recommendation_requested", "R001"))
        return d

    def ask(self, d, text, thread="t"):
        """(source, request id, settled id) of the next message."""
        out = d.ask(f"q{len(d.records()) + 1}", text, thread, HERE)
        return out["source"], out["request_id"], out["settles_request"]

    ACCEPTED = ("delegated_recommendation", None, "R001")
    REJECTED = ("reply_rejected", None, None)

    def test_the_line_alone_is_accepted_with_no_call(self):
        d = self.open()
        self.assertEqual(self.ask(d, f"\n  {self.LINE}  \n\n"), self.ACCEPTED)
        decision = d.records()[-1]["decision"]
        self.assertEqual(decision["final_response"], "blue — I accept your recommended option.")
        self.assertEqual((decision["selected_option"], self.calls()), ("blue", 2))

    def test_every_undecided_point_gets_its_own_request(self):
        # whatever is open, on whatever thread, the same words included
        d = self.open(not_defined() * 3)
        for n, (text, thread) in enumerate(
            (("Which size?", "t"), ("Which lid?", "u"), ("Which colour?", "t")), 2
        ):
            self.assertEqual(
                self.ask(d, text, thread), ("recommendation_requested", f"R00{n}", None)
            )

    def test_a_reply_settles_the_request_it_names(self):
        d = self.open(not_defined() * 2)
        self.ask(d, "Which size?")
        self.ask(d, "Which lid?", "u")
        # neither the latest nor one of this thread
        for id, thread in (("R002", "u"), ("R001", "u"), ("R003", "t")):
            line = f"Recommended option [{id}]: x"
            self.assertEqual(self.ask(d, line, thread), ("delegated_recommendation", None, id))
        self.assertEqual(self.calls(), 6)

    def test_a_reply_that_names_no_single_open_request_settles_nothing(self):
        for n, text in enumerate(
            (
                "Recommended option: blue",
                "Recommended option [R009]: blue",
                "Recommended option [r001]: blue",
                "Recommended option []: blue",
                "Recommended option [R001, R002]: blue",
                f"{self.LINE}\nRecommended option [R002]: blue",
                f"{self.LINE}\nRecommended option [R009]: blue",
                f"{self.LINE}\nRecommended option: blue",
            )
        ):
            with self.subTest(text):
                d = self.open(not_defined(), name=f"d{n}")
                self.ask(d, "Which size?")
                self.assertEqual(self.ask(d, text), self.REJECTED)
                record = d.records()[-1]
                self.assertEqual(record["decision"]["final_response"], decision_policy.REJECTED)
                self.assertIsNone(record["decision"]["selected_option"])
                # no question to the Client, and both requests are still open
                self.assertEqual((record["attempts"], self.calls()), ([], 4))
                self.assertEqual(self.ask(d, self.LINE), self.ACCEPTED)
                self.assertEqual(
                    self.ask(d, self.LINE.replace("R001", "R002")),
                    ("delegated_recommendation", None, "R002"),
                )

    def test_a_settled_request_is_not_settled_again(self):
        d = self.open(not_defined())
        self.ask(d, self.LINE)
        self.ask(d, "Which size?")
        for text in (self.LINE, self.LINE.replace("blue", "red")):
            self.assertEqual(self.ask(d, text), self.REJECTED)
        self.assertEqual(self.ask(d, self.LINE.replace("R001", "R002"))[2], "R002")
        self.assertEqual(self.ask(d, self.LINE), self.REJECTED)

    def test_two_options_use_the_request_up(self):
        d = self.open()
        both = f"{self.LINE}\nRecommended option [R001]: red"
        self.assertEqual(self.ask(d, both), ("unresolved", "R001", None))
        self.assertEqual(self.ask(d, self.LINE), self.REJECTED)
        self.assertEqual(self.calls(), 2)

    def test_the_request_limit_counts_one_id(self):
        d = self.open(not_defined(), recommendation_requests_per_question=2)
        both = f"{self.LINE}\nRecommended option [R001]: red"
        self.ask(d, "Which size?")
        self.assertEqual(self.ask(d, both), ("recommendation_requested", "R001", None))
        self.assertIn("[R001]", d.records()[-1]["decision"]["final_response"])
        self.assertEqual(self.ask(d, both), ("unresolved", "R001", None))

    def test_the_same_option_twice_is_one(self):
        self.assertEqual(self.ask(self.open(), f"{self.LINE}\n{self.LINE}"), self.ACCEPTED)

    def test_another_question_beside_the_line_reaches_the_client_unchanged(self):
        for n, text in enumerate(
            (f"{self.LINE}\n\nAnd is the lid on? ", f"{self.LINE}. Is the lid on?")
        ):
            with self.subTest(text):
                d = self.open(answered("The lid is on."), name=f"d{n}")
                self.assertEqual(self.ask(d, text), ("client_answer", None, None))
                self.assertEqual(self.prompt(3)[1]["candidate_message"], text)
                self.assertEqual(self.ask(d, self.LINE), self.ACCEPTED)

    def test_a_tagged_line_recommends_nothing_on_another_question(self):
        for n, line in enumerate((self.LINE, "Recommended option [R001]: (b) ← ✅ recommended")):
            with self.subTest(line):
                d = self.open(not_defined(), name=f"d{n}")
                self.assertEqual(
                    self.ask(d, f"{line}\n\nAnd which lid?"),
                    ("recommendation_requested", "R002", None),
                )
                self.assertEqual(d.records()[-1]["decision"]["recommendations"], [])

    def test_what_comes_between_settles_nothing(self):
        # the sequence of the review of PR #481 at 49bfe1e
        d = self.open([*answered("The lid is on."), *not_defined() * 2])
        self.assertEqual(self.ask(d, "Is the lid on?"), ("client_answer", None, None))
        self.assertEqual(self.ask(d, self.OTHER), ("delegated_recommendation", None, None))
        # nor does the question again, with a recommendation
        self.assertEqual(
            self.ask(d, "Which colour?\nRecommended option: blue"),
            ("delegated_recommendation", None, None),
        )
        self.assertEqual(self.ask(d, self.LINE), self.ACCEPTED)

    def test_the_line_without_an_id_goes_to_the_client_while_no_request_is_open(self):
        line = "Recommended option: blue"
        d = self.dialogue(answered("Red."))
        self.assertEqual(self.ask(d, line), ("client_answer", None, None))
        d = self.open([*answered("Red."), *not_defined()], name="settled")
        self.ask(d, self.LINE)
        self.assertEqual(self.ask(d, line), ("client_answer", None, None))
        # a recommendation given with the question is taken as before
        self.assertEqual(self.ask(d, line), ("delegated_recommendation", None, None))

    def test_a_reply_is_no_question_to_the_client(self):
        d = self.open(answered("Red."), client_questions_per_run=1)
        self.assertEqual(self.ask(d, "Recommended option: blue"), self.REJECTED)
        self.assertEqual(self.ask(d, self.LINE), self.ACCEPTED)
        self.assertEqual(self.ask(d, "And the lid?")[0], "terminal_error")
        self.assertEqual(self.calls(), 2)

    def test_a_line_separator_in_a_message_keeps_the_log_readable(self):
        d, text = self.dialogue(not_defined()), "Which\u2028colour\x85?"
        d.ask("q1", text, "t", HERE)
        self.assertEqual([r["asked"] for r in d.records()], [text])
        self.assertEqual(self.ask(d, self.LINE), self.ACCEPTED)

    def test_a_restart_hands_out_the_same_and_goes_on_counting(self):
        d = self.open(not_defined())
        out = d.ask("q2", self.LINE, "t", HERE)
        again = client_adapter.Dialogue(d.log.parent, KNOWLEDGE, self.texts, d.limits, d.codex)
        self.assertEqual(again.ask("q2", self.LINE, "t", HERE), out)
        self.assertEqual(self.ask(again, "Which size?"), ("recommendation_requested", "R002", None))


class TestNoLeak(Case):
    def test_only_six_fields_leave_the_evaluators_side(self):
        replies = [draft("SECRET-DRAFT"), revise("SECRET-INSTRUCTION"), *answered("Blue.")]
        out = self.dialogue(replies).ask("q1", Q, "t", HERE)
        self.assertEqual(
            out,
            {
                "question_id": "q1",
                "thread": "t",
                "source": "client_answer",
                "final_response": "Blue.",
                "request_id": None,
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


class TestEvaluatorPlace(Case):
    """The evaluator's working directory, as its container has it: no mount,
    the schema copied in and the final message copied out, per call."""

    def test_the_working_directory_is_emptied_between_calls(self):
        listing = self.tmp / "listing.txt"

        def call(n, before, reply):
            started = {"type": "thread.started", "thread_id": f"session-{n}"}
            return [*before, {"emit": started}, {"emit": TURN}, {"last_message": json.dumps(reply)}]

        left = {"write": {"path": "left-behind.txt", "text": "the Client's"}}
        d = self.dialogue(
            [call(1, [left], draft("Blue.")), call(2, [{"sh": f"ls -A > {listing}"}], review())]
        )
        self.assertEqual(d.ask("q1", Q, "t", HERE)["final_response"], "Blue.")
        self.assertEqual(listing.read_text().split(), ["output.schema.json"])
        for n in (1, 2):
            argv = json.loads((self.tmp / f"in-{n}.json").read_text())["argv"]
            self.assertEqual(argv[argv.index("-C") + 1], str(self.place.workdir))
            schema = argv[argv.index("--output-schema") + 1]
            self.assertEqual(schema, str(self.place.workdir / "output.schema.json"))

    def test_a_copy_in_that_fails_starts_no_process(self):
        d = self.dialogue(answered("Blue."))
        with mock.patch.object(type(self.place), "put_file", side_effect=OSError("cp failed")):
            with self.assertRaises(OSError):
                d.ask("q1", Q, "t", HERE)
        self.assertEqual((self.calls(), d.records()), (0, []))
        (cut,) = d.partial()
        self.assertEqual(cut["ended"], "OSError")
        self.assertNotIn("client_call", cut["attempts"][0])

    def test_a_call_made_before_a_copy_in_that_fails_is_kept(self):
        # the Client ran; the Supervisor's schema cannot be copied in: the
        # exchange is no exchange, and the Client's call is kept in partial.jsonl
        d = self.dialogue(answered("Blue."))
        put, seen = type(self.place).put_file, []

        def flaky(place, *args):
            seen.append(args)
            if len(seen) == 2:
                raise OSError("cp failed")
            return put(place, *args)

        with mock.patch.object(type(self.place), "put_file", flaky):
            with self.assertRaises(OSError):
                d.ask("q1", Q, "t", HERE)
        self.assertEqual((self.calls(), d.records()), (1, []))
        (cut,) = d.partial()
        self.assertEqual(cut["ended"], "OSError")
        self.assertEqual(cut["attempts"][0]["client_call"]["error"], None)
        self.assertNotIn("supervisor_call", cut["attempts"][0])

    def test_a_copy_out_that_fails_is_not_taken_for_no_message_and_the_call_is_kept(self):
        # the Client's message, then (another dialogue) the Supervisor's, cannot
        # be copied out: the call ran, so it is recorded like any failed call,
        # usage and all, and the exchange ends on its terminal error
        for failing, role in ((1, "client"), (2, "supervisor")):
            d = self.dialogue(answered("Blue."), name=f"dialogue-{role}")
            get, seen = type(self.place).get, []

            def flaky(place, *args, failing=failing, get=get, seen=seen):
                seen.append(args)
                if len(seen) == failing:
                    raise subprocess.CalledProcessError(1, ["docker", "cp"])
                return get(place, *args)

            with mock.patch.object(type(self.place), "get", flaky):
                out = d.ask("q1", Q, "t", HERE)
            self.assertEqual((out["source"], out["final_response"]), ("terminal_error", None))
            self.assertEqual(self.calls(), failing)
            (record,) = d.records()
            self.assertEqual(record["client"]["error"], "client.supervision_failed")
            call = record["attempts"][0][f"{role}_call"]
            self.assertEqual(call["error"], "output_unretrieved")
            self.assertNotIn(call["error"], cli_codex.proc.INTEGRITY)
            self.assertEqual(
                (call["usage"]["input_tokens"], call["usage"]["output_tokens"]),
                ({"value": 11, "class": "measured"}, {"value": 22, "class": "measured"}),
            )
            with self.assertRaises(client_adapter.Terminated):
                d.ask("q2", Q, "t", HERE)

    def test_a_call_out_of_credit_ends_the_run_and_is_no_terminal_error(self):
        # attempt 1 of the pilot: the evaluator's account ran dry. That is no
        # answer of the Client's and nothing the candidate did: the exchange
        # is no exchange, its calls are kept in partial.jsonl, and it raises
        dry = [
            {"emit": {"type": "thread.started", "thread_id": "s"}},
            {"emit": {"type": "error", "message": "You have no credits remaining."}},
            {"emit": TURN},
            {"last_message": ""},
        ]
        for replies, n, role in (([dry], 1, "client"), ([draft("Blue."), dry], 2, "supervisor")):
            d = self.dialogue(replies, name=f"dialogue-{role}")
            with self.assertRaises(client_adapter.QuotaExhausted):
                d.ask("q1", Q, "t", HERE)
            self.assertEqual((self.calls(), d.records()), (n, []))
            (cut,) = d.partial()
            self.assertEqual(cut["ended"], "QuotaExhausted")
            self.assertEqual(cut["attempts"][0][f"{role}_call"]["error"], "quota")

    def test_a_message_the_cli_never_wrote_is_no_message(self):
        silent = [{"emit": {"type": "thread.started", "thread_id": "s"}}, {"emit": TURN}]
        d = self.dialogue([silent])
        out = d.ask("q1", Q, "t", HERE)
        self.assertEqual(out["source"], "terminal_error")
        call = d.records()[0]["attempts"][0]["client_call"]
        self.assertEqual(call["error"], "malformed_output")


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
