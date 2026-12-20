#!/usr/bin/env python3
"""The four arms end to end on scripted CLIs, and the containers' command
lines (#479).

    python3 tests/test_arms.py

No model, no network, no container. The candidate is `fake_cli/claude`, the
Client and the Supervisor `fake_cli/codex`, the task invented, and a run lives
in `sandbox.Local`, a plain directory: the path the tests take is not the live
one, which is `sandbox.Docker` and is checked here as command lines only.
"""

import getpass
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runs import (  # noqa: E402
    CLARIFICATION,
    CODE,
    INIT,
    KEY,
    SPEC_TEXT,
    RunCase,
    arms,
    bundle,
    client_adapter,
    drive_c,
    ledger,
    native,
    result,
    sandbox,
    wrote,
)
from scripted import KNOWLEDGE, LIMITS, TURN, answered, draft, not_defined, review  # noqa: E402


def another_model(reply):
    """A scripted evaluator call that ends well and reports another model."""
    return [
        {"emit": {"type": "thread.started", "thread_id": "session-x", "model": "another-model"}},
        {"emit": TURN},
        {"last_message": json.dumps(reply)},
    ]


DONE = "That is all.\n" + arms.FINISHED
SECRETS = ("SECRET-CONTENT", "SECRET-INTERFACE", "SECRET-README")
IMAGE = "sha256:" + "ab" * 32
RESOURCES = {"cpus": 2, "memory_mb": 2048, "pids": 256, "network": "none except loopback"}


def text_of(run_dir):
    """Every byte the run directory holds, as text."""
    return "\n".join(
        p.read_text(errors="replace") for p in sorted(run_dir.rglob("*")) if p.is_file()
    )


def commit(repo, *args):
    """A test's own commit, with its identity given: no host configuration."""
    return drive_c.git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                       "commit", *args)  # fmt: skip


class TestDirectArms(RunCase):
    def test_arm_a_gets_the_request_and_the_delivery_sentence(self):
        out, run_dir, _ = self.generate("A", [self.turn("Done.", wrote())])
        self.assertEqual(self.said(1)[1], self.ctx["public_task"] + "\n\n" + arms.DELIVER)
        self.assertEqual((out["outcome"], out["calls"], out["artifact_files"]), ("completed", 1, 1))
        self.assertEqual((run_dir / "artifacts" / "spec.md").read_text(), SPEC_TEXT)
        self.assertIsNone(out["dialogue"])

    def test_arm_a_gets_nothing_of_the_reference(self):
        self.generate("A", [self.turn("Done.", wrote())])
        for secret in SECRETS:
            self.assertNotIn(secret, self.said(1)[1])

    def test_arm_o_gets_the_reference_requirements_and_only_those(self):
        out, _, _ = self.generate("O", [self.turn("Done.", wrote())])
        said = self.said(1)[1]
        self.assertTrue(said.startswith(self.ctx["public_task"] + "\n\n" + arms.ORACLE))
        self.assertIn("SECRET-CONTENT", said)
        self.assertIn('"ru_id": "RU-001"', said)
        self.assertNotIn("SECRET-INTERFACE", said)
        self.assertNotIn("SECRET-README", said)
        self.assertTrue(said.endswith(arms.DELIVER))
        self.assertEqual(out["outcome"], "completed")

    def test_a_run_that_leaves_no_specification_is_no_artifact(self):
        out, run_dir, _ = self.generate("A", [self.turn("Done.")])
        self.assertEqual((out["outcome"], out["artifact_files"]), ("no_artifact", 0))
        self.assertEqual(json.loads((run_dir / "outcome.json").read_text()), out)

    def test_a_file_written_outside_the_specification_is_a_boundary_violation(self):
        out, run_dir, _ = self.generate("A", [self.turn("Done.", wrote(path="notes/spec.md"))])
        self.assertEqual(
            (out["outcome"], out["reason"]), ("boundary_violation", "workspace_changed")
        )
        self.assertEqual(out["ended_as"], "no_artifact")
        self.assertEqual(
            out["violations"],
            [{"kind": "workspace_changed", "path": "notes", "change": "added"},
             {"kind": "workspace_changed", "path": "notes/spec.md", "change": "added"}],
        )  # fmt: skip

    def test_a_product_file_changed_or_removed_is_a_boundary_violation_too(self):
        for name, script, change in (("changed", "echo x >> app.py", "changed"),
                                     ("removed", "rm app.py", "removed")):  # fmt: skip
            steps = [{"sh": script}]
            out, _, _ = self.generate("B", [self.turn(DONE, wrote(), *steps)], name=name)
            self.assertEqual((out["outcome"], out["ended_as"]), ("boundary_violation", "completed"))
            self.assertEqual(
                [(v["path"], v["change"]) for v in out["violations"]], [("app.py", change)]
            )

    def test_a_fifo_in_the_workspace_is_a_change_and_never_opened(self):
        # opening a FIFO waits for a writer: the walk reads its kind alone. A
        # short bound makes a walk that opened it fail here, not hang
        with mock.patch.object(sandbox, "SH_TIMEOUT", 10):
            for name, script, change in (
                ("added", "mkfifo pipe", "added"),
                ("replaced", "rm app.py && mkfifo app.py", "changed"),
            ):
                out, run_dir, _ = self.generate(
                    "A", [self.turn("Done.", wrote(), {"sh": script})], name=name
                )
                self.assertEqual(
                    (out["outcome"], out["reason"], out["ended_as"]),
                    ("boundary_violation", "workspace_changed", "completed"),
                )
                path = "pipe" if name == "added" else "app.py"
                self.assertEqual(
                    out["violations"],
                    [{"kind": "workspace_changed", "path": path, "change": change}],
                )
                self.assertEqual(bundle.verify(run_dir), [])

    def test_a_fifo_in_the_specification_is_fetched_unopened_and_not_kept(self):
        steps = [{"sh": "mkfifo specification/pipe"}]
        with mock.patch.object(sandbox, "SH_TIMEOUT", 10):
            out, run_dir, _ = self.generate("A", [self.turn("Done.", wrote(), *steps)])
        self.assertEqual((out["outcome"], out["artifact_files"]), ("completed", 1))
        kept = json.loads((run_dir / bundle.MANIFEST).read_text())
        self.assertEqual(kept["skipped"], ["pipe"])

    def test_what_a_cleanup_left_is_sealed_with_the_run(self):
        box = sandbox.Local(self.tmp / "left.box", [str(CODE / "fake_cli" / "claude")],
                            image=self.image())  # fmt: skip
        box.stop = lambda: ["container spec479-a still exists"]
        teardown = lambda: ["network spec479-b-net still exists"]  # noqa: E731
        out, run_dir, _ = self.generate("A", [self.turn("Done.", wrote())], box=box,
                                        teardown=teardown)  # fmt: skip
        self.assertEqual(out["outcome"], "completed")
        self.assertEqual(
            json.loads((run_dir / arms.CLEANUP).read_text()),
            {"left": ["container spec479-a still exists", "network spec479-b-net still exists"]},
        )
        self.assertEqual(bundle.verify(run_dir), [])
        _, clean, _ = self.generate("A", [self.turn("Done.", wrote())], name="clean")
        self.assertFalse((clean / arms.CLEANUP).exists())

    def test_an_evaluator_whose_start_fails_is_torn_down_too(self):
        torn = []

        def setup():
            raise subprocess.CalledProcessError(1, ["docker", "start", "spec479-e"])

        calls = [self.turn("Done.", wrote())]
        out, run_dir, _ = self.generate("A", calls, setup=setup, teardown=lambda: torn.append(1))
        self.assertEqual((out["outcome"], out["reason"]), ("infrastructure", "CalledProcessError"))
        self.assertEqual(torn, [1])
        self.assertEqual(bundle.verify(run_dir), [])

    def test_a_check_that_hangs_ends_the_run_sealed(self):
        # the walk after the run never returns: past the bound, infrastructure
        walk, walks = native.walk_box, []

        def hangs_second(box):
            walks.append(box)
            return walk(box) if len(walks) == 1 else box.sh("sleep 30")

        with mock.patch.object(sandbox, "SH_TIMEOUT", 0.5):
            with mock.patch.object(native, "walk_box", hangs_second):
                out, run_dir, _ = self.generate("A", [self.turn("Done.", wrote())])
        self.assertEqual((out["outcome"], out["reason"]), ("infrastructure", "TimeoutExpired"))
        self.assertEqual(bundle.verify(run_dir), [])
        self.assertIn("TimeoutExpired", (run_dir / arms.ERROR).read_text())

    def test_git_and_the_specification_are_not_a_workspace_change(self):
        steps = [{"sh": "git status >/dev/null && git tag x && mkdir -p specification/a"}]
        out, _, _ = self.generate("A", [self.turn("Done.", wrote(), *steps)])
        self.assertEqual(out["outcome"], "completed")


class TestClarify(RunCase):
    def test_arm_b_starts_from_upstreams_prompt_the_relay_and_the_delivery_sentence(self):
        self.generate("B", [self.turn(DONE, wrote())])
        said = self.said(1)[1]
        self.assertEqual(
            said,
            f"{CLARIFICATION}\n\n{arms.RELAY} {arms.DELIVER}\n\n{self.ctx['public_task']}",
        )
        for secret in SECRETS:
            self.assertNotIn(secret, said)

    def test_only_arm_b_is_told_of_the_relay(self):
        for arm in "AO":
            self.generate(arm, [self.turn("Done.", wrote())], name=arm)
            self.assertNotIn(arms.RELAY, self.said(self.n)[1])
            self.assertEqual(self.said(self.n)[1].count(arms.DELIVER), 1)

    def test_a_turn_goes_to_the_client_unchanged_and_the_reply_resumes_the_session(self):
        calls = [self.turn("Which colour?\n- (a) red\n- (b) blue"), self.turn(DONE, wrote())]
        out, run_dir, _ = self.generate("B", calls, [*answered("Blue.")])
        exchange = json.loads((run_dir / "dialogue" / "exchanges.jsonl").read_text())
        self.assertEqual(exchange["asked"], "Which colour?\n- (a) red\n- (b) blue")
        self.assertEqual(exchange["origin"], {"by": "candidate", "turn": 1})
        argv, said = self.said(2)
        self.assertEqual(said, "Blue.")
        first = json.loads((run_dir / "calls.json").read_text())[0]["session_id"]
        self.assertEqual(argv[argv.index("--resume") + 1], first)
        self.assertEqual((out["outcome"], out["calls"]), ("completed", 2))
        self.assertEqual(out["dialogue"]["decisions_by_source"], {"client_answer": 1})
        self.assertEqual(out["dialogue"]["client_questions"], 1)

    def test_the_last_line_ends_clarification(self):
        self.assertTrue(arms.finished("Thanks.\n\n" + arms.FINISHED + "\n\n"))
        self.assertTrue(arms.finished("`" + arms.FINISHED + "`"))
        self.assertFalse(arms.finished(arms.FINISHED + "\nOne more question: which lid?"))
        self.assertFalse(arms.finished(""))
        # a finished turn is not sent to the Client
        out, _, _ = self.generate("B", [self.turn(DONE, wrote())])
        self.assertEqual(out["dialogue"]["exchanges"], 0)

    def test_an_open_request_does_not_end_arm_b_and_is_recorded(self):
        calls = [self.turn("Which colour?"), self.turn(DONE, wrote())]
        out, _, _ = self.generate("B", calls, [*not_defined()])
        self.assertEqual(out["outcome"], "completed")
        self.assertEqual(out["dialogue"]["open_requests"], ["R001"])
        self.assertEqual(out["dialogue"]["decisions_by_source"], {"recommendation_requested": 1})
        self.assertIn("[R001]", self.said(2)[1])

    def test_a_settled_request_is_not_open(self):
        calls = [
            self.turn("Which colour?"),
            self.turn("Recommended option [R001]: blue"),
            self.turn(DONE, wrote()),
        ]
        out, _, _ = self.generate("B", calls, [*not_defined()])
        self.assertEqual(out["dialogue"]["open_requests"], [])
        self.assertEqual(
            out["dialogue"]["decisions_by_source"],
            {"delegated_recommendation": 1, "recommendation_requested": 1},
        )

    def test_an_unresolved_item_does_not_end_arm_b_and_is_recorded(self):
        calls = [self.turn("Which colour?"), self.turn(DONE, wrote())]
        limits = {"recommendation_requests_per_question": 0}
        out, _, _ = self.generate("B", calls, [*not_defined()], limits=limits)
        self.assertEqual(out["outcome"], "completed")
        self.assertEqual(out["dialogue"]["unresolved"], ["B001"])

    def test_arm_b_ends_when_the_dialogue_does_and_keeps_what_was_written(self):
        calls = [self.turn("Which colour?", wrote())]
        out, run_dir, _ = self.generate("B", calls, limits={"client_questions_per_run": 0})
        self.assertEqual((out["outcome"], out["reason"]), ("dialogue_ended", "terminal_error"))
        self.assertEqual(out["artifact_files"], 1)
        self.assertEqual(out["dialogue"]["decisions_by_source"], {"terminal_error": 1})
        self.assertTrue((run_dir / "raw" / "claude" / "001.jsonl").is_file())

    def test_an_evaluator_call_whose_output_is_lost_ends_arm_b_and_is_counted(self):
        # the Client ran but its message could not be copied out: the exchange
        # ends on a terminal error as for any failed call, and the call is in
        # usage.json, so the ledger counts its spend
        get = sandbox.Local.get

        def unfetchable(place, path, *args):
            if path == client_adapter.cli_codex.LAST_NAME:
                raise subprocess.CalledProcessError(1, ["docker", "cp"])
            return get(place, path, *args)

        calls = [self.turn("Which colour?", wrote())]
        with mock.patch.object(sandbox.Local, "get", unfetchable):
            out, run_dir, _ = self.generate("B", calls, answered("Blue."))
        self.assertEqual((out["outcome"], out["reason"]), ("dialogue_ended", "terminal_error"))
        self.assertEqual(out["integrity_violations"], [])
        usage = json.loads((run_dir / "usage.json").read_text())
        self.assertEqual(
            [(u["role"], u["error"]) for u in usage],
            [("candidate", None), ("client", "output_unretrieved")],
        )
        self.assertEqual(usage[1]["usage"]["input_tokens"], {"value": 11, "class": "measured"})
        self.assertIsNone(ledger.unaccounted(run_dir, usage))

    def test_an_evaluator_call_before_a_failed_copy_in_is_counted(self):
        # the Client ran; the Supervisor's schema cannot be copied in: the run
        # ends as infrastructure and the Client's call is in usage.json all the same
        put, seen = sandbox.Local.put_file, []

        def flaky(place, *args):
            seen.append(args)
            if len(seen) == 2:
                raise OSError("cp failed")
            return put(place, *args)

        calls = [self.turn("Which colour?", wrote())]
        with mock.patch.object(sandbox.Local, "put_file", flaky):
            out, run_dir, _ = self.generate("B", calls, answered("Blue."))
        self.assertEqual((out["outcome"], out["reason"]), ("infrastructure", "OSError"))
        self.assertEqual(out["dialogue"]["partial_exchanges"], 1)
        usage = json.loads((run_dir / "usage.json").read_text())
        self.assertEqual([u["role"] for u in usage], ["candidate", "client"])
        self.assertIsNone(ledger.unaccounted(run_dir, usage))

    def test_an_evaluator_out_of_credit_ends_arm_b_as_infrastructure(self):
        # attempt 1 of the pilot: such a run ended dialogue_ended, as if the
        # candidate had caused it
        dry = [
            {"emit": {"type": "thread.started", "thread_id": "s"}},
            {"emit": {"type": "turn.failed", "error": {"message": "no credits remaining"}}},
            {"exit": 1},
        ]
        calls = [self.turn("Which colour?", wrote())]
        out, run_dir, _ = self.generate("B", calls, [dry])
        self.assertEqual((out["outcome"], out["reason"]), ("infrastructure", "QuotaExhausted"))
        self.assertEqual((out["integrity_violations"], out["dialogue"]["partial_exchanges"]),
                         ([], 1))  # fmt: skip
        usage = json.loads((run_dir / "usage.json").read_text())
        self.assertEqual([(u["role"], u["error"]) for u in usage],
                         [("candidate", None), ("client", "quota")])  # fmt: skip
        self.assertIsNone(ledger.unaccounted(run_dir, usage))
        self.assertIn("QuotaExhausted", (run_dir / "error.txt").read_text())

    def test_arm_b_ends_before_a_turn_past_its_limit_and_keeps_what_was_written(self):
        # recommendation lines naming no open request: the policy rejects
        # each one and asks the Client nothing, so only the turn limit ends it
        calls = [self.turn("Recommended option [R009]: blue", wrote())] * 3
        out, run_dir, _ = self.generate("B", calls, limits={"arm_b_turns_per_run": 3})
        self.assertEqual((out["outcome"], out["reason"]), ("round_limit", "arm_b_turns_per_run"))
        self.assertEqual((out["calls"], out["artifact_files"]), (3, 1))
        self.assertEqual(out["dialogue"]["client_questions"], 0)
        self.assertEqual(out["dialogue"]["exchanges"], 2)
        self.assertEqual(out["dialogue"]["decisions_by_source"], {"reply_rejected": 2})

    def test_a_run_that_finishes_on_its_last_allowed_turn_is_complete(self):
        calls = [self.turn("Which colour?"), self.turn(DONE, wrote())]
        out, _, _ = self.generate(
            "B", calls, [*answered("Blue.")], limits={"arm_b_turns_per_run": 2}
        )
        self.assertEqual((out["outcome"], out["calls"]), ("completed", 2))

    def test_arm_b_needs_its_turn_limit(self):
        with self.assertRaises(ValueError):
            self.generate("B", [self.turn(DONE, wrote())], limits={"arm_b_turns_per_run": None})

    def test_a_turn_that_says_nothing_fails_the_run(self):
        out, _, _ = self.generate("B", [self.turn("  \n")])
        self.assertEqual((out["outcome"], out["reason"]), ("agent_failed", "empty_turn"))


class TestEvaluatorPlace(RunCase):
    def test_a_copy_in_that_fails_ends_the_run_before_any_evaluator_call(self):
        calls = [self.turn("Which colour?"), self.turn(DONE, wrote())]
        with mock.patch.object(sandbox.Local, "put_file", side_effect=OSError("cp failed")):
            out, run_dir, _ = self.generate("B", calls, [*answered("Blue.")])
        self.assertEqual((out["outcome"], out["reason"]), ("infrastructure", "OSError"))
        self.assertFalse(Path(str(self.tmp / "run.codex.json") + ".count").exists())
        self.assertEqual((out["dialogue"]["exchanges"], out["calls"]), (0, 1))
        bundle.verify(run_dir)

    def test_nothing_a_role_sees_names_the_run_the_arm_or_the_user(self):
        # its argv, its working directory, its stdin and the files it finds
        # there; the fixture's directory stands where the container's /work is
        run_id = "07-SWECLAR-013-B-r1"
        calls = [self.turn("Which colour?"), self.turn(DONE, wrote())]
        replies = [draft("Blue."), review(), *answered("Red.")]
        listing = self.tmp / "found.txt"
        replies[1] = [{"sh": f"cat * > {listing}"}, *self.steps(0, review())[1:]]
        out, _, _ = self.generate("B", calls, replies, run_id=run_id)
        self.assertEqual(out["outcome"], "completed")
        work = str(self.tmp / "run.evaluator" / "work")
        hidden = (run_id, "-B-", '"arm"', "arm B", getpass.getuser())
        for n in (1, 2):
            seen = (self.tmp / f"in-{n}.json").read_text().replace(work, "/work")
            for word in hidden:
                self.assertNotIn(word, seen)
            argv = json.loads(seen)["argv"]
            self.assertEqual(argv[argv.index("-C") + 1], "/work")
        found = listing.read_text()
        self.assertIn('"type"', found)  # the schema, and only that
        for word in hidden:
            self.assertNotIn(word, found)


class TestNativeWorkspace(RunCase):
    def test_a_special_file_is_its_kind_and_mode_never_an_empty_file(self):
        empty, fifo = self.tmp / "empty", self.tmp / "fifo"
        empty.mkdir()
        fifo.mkdir()
        (empty / "x").write_bytes(b"")
        os.mkfifo(fifo / "x")
        os.chmod(empty / "x", 0o644)
        os.chmod(fifo / "x", 0o644)
        self.assertEqual(native.walk(fifo)["x"][0], "p")
        self.assertNotEqual(native.walk(empty)["x"], native.walk(fifo)["x"])

    def mismatch(self, change):
        self.n_images = getattr(self, "n_images", 0) + 1
        image = self.tmp / f"changed-image-{self.n_images}"
        drive_c.shutil.copytree(self.image(), image)
        change(image)
        box = sandbox.Local(
            self.tmp / f"native-{self.n_images}.box",
            [str(CODE / "fake_cli" / "claude")],
            image=image,
        )
        name = f"native-{self.n_images}"
        out, run_dir, _ = self.generate("A", [self.turn("Done.", wrote())], name=name, box=box)
        self.assertEqual((out["outcome"], out["reason"], out["calls"]),
                         ("infrastructure", "container_mismatch", 0))  # fmt: skip
        (violation,) = out["integrity_violations"]
        return violation["problems"]

    def test_the_images_workspace_is_the_pinned_starter_in_its_native_repository(self):
        native_commit = drive_c.git(self.image(), "rev-parse", "HEAD").strip()
        self.assertEqual(
            drive_c.git(self.image(), "symbolic-ref", "HEAD").strip(), "refs/heads/master"
        )
        self.assertEqual(native.commit(self.ctx["workspace"], self.tmp / "again"), native_commit)

        class Watched(sandbox.Local):
            puts = []

            def put(self, source, dest):
                Watched.puts.append(dest)
                super().put(source, dest)

        box = Watched(
            self.tmp / "watched.box", [str(CODE / "fake_cli" / "claude")], image=self.image()
        )
        out, _, _ = self.generate("A", [self.turn("Done.", wrote())], box=box)
        self.assertEqual((out["outcome"], Watched.puts), ("completed", []))  # nothing copied in

    def test_a_file_that_differs_from_the_starter_is_a_mismatch(self):
        def edit(image):
            (image / "app.py").write_text("print('other')\n")
            commit(image, "-qam", "x")

        self.assertEqual(self.mismatch(edit)[0], "workspace changed app.py")
        self.assertEqual(self.mismatch(lambda i: (i / "extra.py").write_text(""))[:1],
                         ["workspace added extra.py"])  # fmt: skip

    def test_a_mode_that_differs_from_the_starter_is_a_mismatch(self):
        self.assertEqual(
            self.mismatch(lambda i: (i / "app.py").chmod(0o755))[0], "workspace changed app.py"
        )

    def test_a_repository_that_is_not_the_native_one_is_a_mismatch(self):
        problems = self.mismatch(lambda i: commit(i, "-q", "--allow-empty", "-m", "x"))
        self.assertTrue(problems[0].startswith("HEAD "), problems)
        problems = self.mismatch(lambda i: drive_c.git(i, "branch", "-q", "-m", "main"))
        self.assertEqual(problems, ["branch refs/heads/main, not master", "refs refs/heads/main"])
        problems = self.mismatch(lambda i: drive_c.git(i, "tag", "t"))
        self.assertEqual(problems, ["refs refs/heads/master, refs/tags/t"])

    def test_a_workspace_that_is_not_clean_is_a_mismatch(self):
        problems = self.mismatch(lambda i: drive_c.git(i, "rm", "-q", "--cached", "app.py"))
        # staged as removed, and there untracked
        self.assertEqual(problems, ["2 path(s) not clean"])


class TestContainerMismatch(RunCase):
    def test_a_candidate_container_that_is_not_the_one_asked_for_makes_no_call(self):
        create = sandbox.candidate_create(
            "01-T-A-r1", IMAGE, "linux/amd64", RESOURCES, "candidate-net", "/workspace"
        )
        run = Recorder(inspected(create, Mounts=[{"Type": "bind"}]))
        box = sandbox.Docker("01-T-A-r1", create, "/workspace", ["claude"], run=run)
        out, run_dir, _ = self.generate("A", [self.turn("Done.", wrote())], box=box)
        self.assertEqual((out["outcome"], out["reason"], out["calls"]),
                         ("infrastructure", "container_mismatch", 0))  # fmt: skip
        (found,) = out["integrity_violations"]
        self.assertEqual(
            (found["class"], found["call"], found["problems"]),
            ("container_mismatch", "spec479-01-T-A-r1", ["1 mount(s)"]),
        )
        self.assertIn(found["class"], arms.proc.INTEGRITY)
        self.assertEqual(
            [a[1] for a in run.argvs], ["create", "start", "inspect", "rm", "container"]
        )  # the last: the check that it is gone
        bundle.verify(run_dir)

    def test_an_evaluator_container_that_is_not_the_one_asked_for_makes_no_call(self):
        def setup():
            raise sandbox.ContainerMismatch("spec479-eval-x", ["user None, not '1000:1000'"])

        out, _, _ = self.generate("B", [self.turn("Done.", wrote())], setup=setup)
        self.assertEqual((out["outcome"], out["reason"], out["calls"]),
                         ("infrastructure", "container_mismatch", 0))  # fmt: skip
        self.assertEqual(out["integrity_violations"][0]["call"], "spec479-eval-x")
        self.assertFalse(Path(str(self.tmp / "run.codex.json") + ".count").exists())


class TestOutcomes(RunCase):
    def test_a_failed_call_is_an_outcome_with_its_history(self):
        calls = [[{"emit": {"type": "odd"}}, wrote(), {"stderr": "it broke\n"}, {"exit": 3}]]
        out, run_dir, box = self.generate("A", calls)
        self.assertEqual((out["outcome"], out["reason"]), ("agent_failed", "nonzero_exit"))
        self.assertEqual((run_dir / "raw" / "claude" / "001.stderr").read_text(), "it broke\n")
        self.assertIn('"odd"', (run_dir / "raw" / "claude" / "001.jsonl").read_text())
        self.assertEqual(out["artifact_files"], 1)
        self.assertEqual(
            json.loads((run_dir / "usage.json").read_text())[0]["error"], "nonzero_exit"
        )
        self.assertTrue(box.stopped)

    def test_a_candidate_call_that_is_not_the_approved_instrument_is_an_integrity_violation(self):
        for cls, model in (("model_mismatch", "another-model"), ("model_unreported", None)):
            with self.subTest(cls):
                self.setUp()
                calls = [[{"emit": {**INIT, "model": model}}, wrote(), {"emit": result()}]]
                out, run_dir, _ = self.generate("A", calls)
                self.assertEqual((out["outcome"], out["reason"]), ("agent_failed", cls))
                self.assertEqual(
                    out["integrity_violations"], [{"role": "candidate", "call": 1, "class": cls}]
                )
                self.assertEqual((out["artifact_files"], bundle.verify(run_dir)), (1, []))

    def test_every_call_of_a_run_is_read_for_integrity(self):
        calls = [{"error": None}, {"error": "session_mismatch"}, {"error": "timeout"}]
        attempt = {
            "attempt": 2,
            "client_call": {"error": "auth"},
            "supervisor_call": {"error": "session_mismatch"},
        }
        exchanges = [{"question_id": "Q7", "attempts": [{"attempt": 1}, attempt]}]
        self.assertEqual(
            arms.integrity(calls, exchanges),
            [
                {"role": "candidate", "call": 2, "class": "session_mismatch"},
                {"role": "supervisor", "call": "Q7/2", "class": "session_mismatch"},
            ],
        )

    def test_an_ordinary_failure_and_a_good_run_list_no_integrity_violation(self):
        out, _, _ = self.generate("A", [[{"stderr": "it broke\n"}, {"exit": 3}]])
        self.assertEqual((out["outcome"], out["integrity_violations"]), ("agent_failed", []))
        out, _, _ = self.generate("A", [self.turn("Done.", wrote())], name="good")
        self.assertEqual((out["outcome"], out["integrity_violations"]), ("completed", []))

    def test_an_evaluator_call_that_is_not_the_approved_instrument_is_one_too(self):
        cases = {
            "client": [another_model(draft("Blue."))],
            "supervisor": [draft("Blue."), another_model(review())],
        }
        for role, replies in cases.items():
            with self.subTest(role):
                self.setUp()
                calls = [self.turn("Which colour?", wrote())]
                out, _, _ = self.generate("B", calls, replies)
                self.assertEqual(out["outcome"], "dialogue_ended")
                self.assertEqual(
                    out["integrity_violations"],
                    [{"role": role, "call": "B001/1", "class": "model_mismatch"}],
                )

    def test_a_timed_out_call_ends_the_run(self):
        calls = [[{"sleep": 30}]]
        out, _, box = self.generate("O", calls, limits={"process_timeout_seconds": 1})
        self.assertEqual((out["outcome"], out["reason"]), ("timeout", "process_timeout_seconds"))
        self.assertTrue(box.stopped)

    def test_the_wall_limit_bounds_a_call_and_ends_the_run(self):
        calls = [[{"sleep": 5}]]
        out, _, _ = self.generate("A", calls, limits={"run_wall_seconds": 1})
        self.assertEqual(out["outcome"], "timeout")
        out, _, _ = self.generate("A", calls, name="late", limits={"run_wall_seconds": 0})
        self.assertEqual(
            (out["outcome"], out["reason"], out["calls"]), ("timeout", "run_wall_seconds", 0)
        )

    def test_the_wall_limit_bounds_the_clients_call_in_arm_b(self):
        calls = [self.turn("Which colour?", wrote())]
        out, run_dir, _ = self.generate(
            "B", calls, [[{"sleep": 30}], review()], limits={"run_wall_seconds": 3}
        )
        self.assertEqual((out["outcome"], out["reason"]), ("timeout", "run_wall_seconds"))
        # the Client's call was cut, and no Supervisor was started after it
        self.assertEqual((self.tmp / "run.codex.json.count").read_text(), "1")
        self.assertEqual(out["dialogue"]["decisions_by_source"], {"terminal_error": 1})
        self.assertEqual(out["artifact_files"], 1)

    def test_an_exchange_the_wall_limit_stops_between_two_calls_is_kept(self):
        class Late(client_adapter.Dialogue):
            def _call(self, *a):
                try:
                    return super()._call(*a)
                finally:
                    self.deadline = time.monotonic() - 1  # the limit passes during the call

        calls = [self.turn("Which colour?", wrote())]
        with mock.patch.object(client_adapter, "Dialogue", Late):
            out, run_dir, _ = self.generate("B", calls, answered("Blue."))
        self.assertEqual((out["outcome"], out["reason"]), ("timeout", "run_wall_seconds"))
        self.assertEqual(
            (out["dialogue"]["exchanges"], out["dialogue"]["partial_exchanges"]), (0, 1)
        )
        (cut,) = [json.loads(x) for x in (run_dir / "dialogue" / "partial.jsonl").open()]
        self.assertEqual((cut["question_id"], cut["asked"]), ("B001", "Which colour?"))
        usage = json.loads((run_dir / "usage.json").read_text())
        self.assertEqual(
            [(u["role"], u["call"]) for u in usage], [("candidate", 1), ("client", "B001/1")]
        )
        self.assertEqual(bundle.verify(run_dir), [])

    def test_the_usage_of_every_call_of_a_run_is_kept_with_its_role(self):
        calls = [self.turn("Which colour?"), self.turn(DONE, wrote())]
        _, run_dir, _ = self.generate("B", calls, answered("Blue."))
        usage = json.loads((run_dir / "usage.json").read_text())
        self.assertEqual(
            [(u["role"], u["call"]) for u in usage],
            [("candidate", 1), ("candidate", 2), ("client", "B001/1"), ("supervisor", "B001/1")],
        )
        for u in usage:
            self.assertEqual(
                sorted(u),
                ["call", "cli_version", "error", "reported_model", "role", "timing", "usage"],
            )

    def test_a_defect_ends_the_run_sealed_with_its_traceback(self):
        class Defect(sandbox.Local):
            def sh(self, script, check=True):
                raise KeyError("a programming error")

        box = Defect(self.tmp / "defect.box", ["unused"])
        out, run_dir, _ = self.generate("A", [self.turn("Done.")], box=box)
        self.assertEqual((out["outcome"], out["reason"]), ("infrastructure", "KeyError"))
        said = (run_dir / "error.txt").read_text()
        self.assertIn("Traceback (most recent call last)", said)
        self.assertIn("KeyError: 'a programming error'", said)
        self.assertTrue(box.stopped)
        self.assertEqual(bundle.verify(run_dir), [])

    def test_a_run_that_ends_on_no_exception_has_no_traceback(self):
        _, run_dir, _ = self.generate("A", [self.turn("Done.", wrote())])
        self.assertFalse((run_dir / "error.txt").exists())

    def test_a_setup_that_fails_ends_the_run_sealed_before_any_call(self):
        def setup():
            raise OSError("the evaluator's container did not start")

        box = sandbox.Local(self.tmp / "setup.box", [str(CODE / "fake_cli" / "claude")])
        out, run_dir, _ = self.generate("A", [self.turn("Done.")], box=box, setup=setup)
        self.assertEqual((out["outcome"], out["reason"]), ("infrastructure", "OSError"))
        self.assertEqual((out["calls"], box.root.exists()), (0, False))
        self.assertTrue(box.stopped)
        self.assertEqual(bundle.verify(run_dir), [])

    def test_the_dialogue_a_setup_returns_is_the_runs(self):
        calls = [self.turn("Which colour?"), self.turn(DONE, wrote())]
        made = []

        def setup():
            made.append(
                client_adapter.Dialogue(
                    self.tmp / "made", KNOWLEDGE, self.texts, LIMITS,
                    self.codex(answered("Blue."), "made"),
                )
            )  # fmt: skip
            return made[0]

        out, _, _ = self.generate("A", calls, name="made-run", setup=setup)
        self.assertEqual(out["dialogue"]["exchanges"], 0)
        self.assertIsNotNone(made[0].deadline)

    def test_the_dialogue_has_the_runs_deadline(self):
        seen = []

        class Seen(client_adapter.Dialogue):
            def ask(self, *a):
                seen.append(self.deadline)
                return super().ask(*a)

        calls = [self.turn("Which colour?"), self.turn("CLARIFICATION FINISHED", wrote())]
        with mock.patch.object(client_adapter, "Dialogue", Seen):
            before = time.monotonic()
            out, _, _ = self.generate("B", calls, answered("Blue."))
        self.assertEqual(out["outcome"], "completed")
        self.assertTrue(before + 59 < seen[0] < time.monotonic() + 60)

    def test_a_specification_that_cannot_be_fetched_is_infrastructure_with_no_artifact(self):
        class HalfCopied(sandbox.Local):
            def get(self, path, dest):
                Path(dest).mkdir()
                (Path(dest) / "half.md").write_text("half a spec")
                raise subprocess.CalledProcessError(1, ["docker", "cp"])

        box = HalfCopied(
            self.tmp / "half.box", [str(CODE / "fake_cli" / "claude")], image=self.image()
        )
        out, run_dir, _ = self.generate("A", [self.turn("Done.", wrote())], box=box)
        self.assertEqual((out["outcome"], out["reason"]), ("infrastructure", "CalledProcessError"))
        self.assertEqual((out["calls"], out["artifact_files"]), (1, 0))
        self.assertEqual(list((run_dir / "artifacts").iterdir()), [])
        self.assertEqual(bundle.verify(run_dir), [])

    def test_a_run_that_did_not_complete_keeps_the_specification_it_left(self):
        calls = [[{"emit": INIT}, wrote(), {"sleep": 30}]]
        out, run_dir, _ = self.generate("A", calls, limits={"process_timeout_seconds": 2})
        self.assertEqual((out["outcome"], out["artifact_files"]), ("timeout", 1))
        self.assertEqual((run_dir / "artifacts" / "spec.md").read_text(), SPEC_TEXT)

    def test_a_sandbox_that_fails_is_infrastructure_and_nothing_is_retried(self):
        class Broken(sandbox.Local):
            starts = 0

            def sh(self, script, check=True):
                Broken.starts += 1
                raise subprocess.CalledProcessError(1, ["docker", "exec"])

        box = Broken(self.tmp / "broken.box", ["unused"])
        out, run_dir, _ = self.generate("A", [self.turn("Done.")], box=box)
        self.assertEqual((out["outcome"], out["reason"]), ("infrastructure", "CalledProcessError"))
        self.assertEqual((out["calls"], Broken.starts), (0, 1))
        self.assertTrue(box.stopped)
        self.assertEqual(bundle.verify(run_dir), [])

    def test_the_sandbox_is_removed_after_a_good_run_too(self):
        _, _, box = self.generate("A", [self.turn("Done.", wrote())])
        self.assertTrue(box.stopped)

    def test_a_finished_run_is_sealed(self):
        _, run_dir, _ = self.generate("A", [self.turn("Done.", wrote())])
        self.assertEqual(bundle.verify(run_dir), [])
        with self.assertRaises(PermissionError):
            open(run_dir / "outcome.json", "w")
        manifest = json.loads((run_dir / "manifest.json").read_text())
        self.assertEqual((manifest["arm"], manifest["candidate_model"]), ("A", "candidate-model"))

    def test_a_run_directory_is_never_written_twice(self):
        self.generate("A", [self.turn("Done.", wrote())])
        again = sandbox.Local(self.tmp / "again.box", [])
        with self.assertRaises(FileExistsError):
            self.generate("A", [self.turn("Done.", wrote())], box=again)
        self.assertFalse(again.root.exists())  # refused before anything was started

    def test_a_limit_without_a_value_refuses_the_run(self):
        with self.assertRaises(ValueError):
            self.generate("A", [self.turn("Done.")], limits={"run_wall_seconds": None})

    def test_what_the_run_belongs_to_is_recorded_as_given(self):
        meta = {"protocol_revision": 3, "protocol_digest": "d" * 64}
        _, run_dir, _ = self.generate("A", [self.turn("Done.", wrote())], meta=meta)
        manifest = json.loads((run_dir / "manifest.json").read_text())
        self.assertEqual(manifest["protocol_digest"], "d" * 64)

    def test_a_variables_value_is_in_no_file_of_the_run(self):
        calls = [self.turn("Done.", {"env": True}, wrote())]
        _, run_dir, _ = self.generate("A", calls)
        (value,) = KEY.values()
        self.assertNotIn(value, text_of(run_dir))
        self.assertIn("CANDIDATE_KEY", (run_dir / "raw" / "claude" / "001.jsonl").read_text())


# ---- arm C: scripted passes, invented wording. Each is what one
# `/roz-gate:patrol` pass would do on the forge, as shell commands
AGENT = "git -c user.name=agent -c user.email=agent@example.invalid"
SUMMARY = """set -eu
gh issue comment 1 --body-file - <<'EOF'
**[intake] · summary**

Blue boxes, stacked.
EOF
"""
QUESTION = """set -eu
gh issue comment 1 --body-file - <<'EOF'
**[intake]** One question.

**Q1 · Colour**
- (a) red
- (b) blue%s
EOF
"""
SPEC = (
    """set -eu
gh issue edit 1 --remove-label "status: ready-for-spec" --add-label "track: spec" \\
  --add-label "status: in-spec-review"
git checkout -q -b spec/1
mkdir -p specs/1 && printf '# Spec #1\\n\\nBoxes are stacked by colour.\\n' > specs/1/spec.md
%s
git add -A specs && """
    + AGENT
    + """ commit -q -m "spec #1"
git push -q origin spec/1
gh pr create --base main --head spec/1 --title "Spec: #1 Boxes" --body "Closes #1" >/dev/null
%s
"""
)
IMPLEMENTER = {
    "type": "assistant",
    "message": {
        "id": "m1",
        "model": "candidate-model",
        "content": [
            {"type": "text", "text": "Dispatching."},
            {"type": "tool_use", "name": "Task", "input": {"subagent_type": "implementer"}},
        ],
    },
}
REVIEWER = json.loads(json.dumps(IMPLEMENTER).replace('"implementer"', '"roz-gate:product"'))


def spec(before="", after=""):
    return {"sh": SPEC % (before, after)}


class ArmCCase(RunCase):
    def run_c(self, *passes, replies=(), **kw):
        calls = [self.turn("Pass done.", *steps) for steps in passes]
        return self.generate("C", calls, replies, **kw)

    def good(self, *more, **kw):
        """Intake's summary, then the spec CR: the holder's two gates."""
        return self.run_c([{"sh": SUMMARY}], [spec()], *more, **kw)


class TestArmC(ArmCCase):
    def set_up(self, image, kind=sandbox.Local):
        """`drive_c.setup` alone, in a box started from `image`."""
        box = kind(self.tmp / "setup-c.box", [], image=image)
        box.start()
        plugin = self.plugin()
        forge = drive_c.Forge(self.tmp / "forge", plugin["stub"])
        tmp = self.tmp / "setup-tmp"
        tmp.mkdir()
        try:
            base, self.url = drive_c.setup(box, forge, self.ctx, plugin, tmp)
        finally:
            forge.stop()
        self.forge_port = forge.port
        return box, base

    def test_the_forge_is_reached_where_the_sandbox_says(self):
        asked = []

        class Forwarded(sandbox.Local):
            # a container's forge door; here the host's port as it is
            def forward(self, port):
                asked.append(port)
                return "127.0.0.1", port

        self.set_up(self.image(), kind=Forwarded)
        self.assertEqual(asked, [self.forge_port])
        self.assertEqual(self.url, "http://127.0.0.1:%d" % self.forge_port)

    def test_the_sandbox_is_a_fresh_clone_of_main_on_the_native_commit(self):
        box, base = self.set_up(self.image())
        native_commit = drive_c.git(self.image(), "rev-parse", "HEAD").strip()
        git = lambda *a: box.sh("git " + " ".join(a)).stdout.strip()  # noqa: E731
        self.assertEqual(
            (git("rev-parse", "HEAD"), git("rev-parse", "HEAD^")), (base, native_commit)
        )
        self.assertEqual(git("log", "'--format=%an %aI %s'", "-1", "HEAD^"),
                         "Benchmark 2000-01-01T00:00:00Z Independent starter")  # fmt: skip
        self.assertEqual(git("rev-parse", "--abbrev-ref", "HEAD@{upstream}"), "origin/main")

    def test_a_commit_in_a_worktree_needs_no_identity_from_the_host(self):
        # attempt 1, run 03: the image has no git identity and the plugin's
        # spec commit failed; the repository now carries one of its own
        none = {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "user.useConfigOnly",
            "GIT_CONFIG_VALUE_0": "true",
        }
        tree = ".git/roz-gate/wt/spec-1"
        with mock.patch.dict(os.environ, none):
            box, base = self.set_up(self.image())
            box.sh(f"git worktree add -q {tree} -b spec/1 main")
            box.sh(f"cd {tree} && mkdir -p specs/1 && echo spec > specs/1/spec.md && "
                   "git add specs && git commit -q -m spec")  # fmt: skip
            author = box.sh("git log -1 --format='%an <%ae>' spec/1").stdout.strip()
            found = drive_c.trees_changed(box, base, "specs")
        self.assertEqual(author, "roz-gate candidate <candidate@spec479.invalid>")
        self.assertEqual(found, [])  # the identity is no product file

    def test_the_images_own_history_branch_and_remote_are_not_kept(self):
        # item 5: a workspace that already is a repository, with history of
        # its own, a branch that is not main and a remote; none of it is left
        image = self.tmp / "own-history"
        drive_c.shutil.copytree(self.image(), image)
        drive_c.git(image, "checkout", "-q", "-b", "work")
        commit(image, "-q", "--allow-empty", "-m", "own")
        drive_c.git(image, "remote", "add", "origin", "https://example.invalid/elsewhere.git")
        own = drive_c.git(image, "rev-parse", "HEAD").strip()
        box, base = self.set_up(image)
        refs = box.sh("git for-each-ref --format='%(refname)'").stdout.split()
        self.assertEqual(
            refs, ["refs/heads/main", "refs/remotes/origin/HEAD", "refs/remotes/origin/main"]
        )
        self.assertEqual(
            box.sh("git remote get-url origin").stdout.split("/")[-2:], ["git", "origin.git\n"]
        )
        self.assertNotEqual(box.sh(f"git cat-file -t {own}", check=False).returncode, 0)
        self.assertEqual(box.sh("git reflog --format=%gs").stdout, "reset: moving to origin/main\n")

    def test_a_sandbox_repository_left_otherwise_ends_the_setup(self):
        for more, problem in (
            ("git branch extra", "refs refs/heads/extra"),
            ("echo stray | git hash-object -w --stdin", "1 unreachable object(s)"),
            ("git checkout -q -b other", "branch refs/heads/other, not refs/heads/main"),
            (
                "git reset -q --hard HEAD",
                "reflog reset: moving to HEAD | reset: moving to origin/main",
            ),
        ):
            with self.subTest(more):
                self.setUp()
                with mock.patch.object(drive_c, "CLONE", drive_c.CLONE + " && " + more):
                    with self.assertRaises(sandbox.ContainerMismatch) as raised:
                        self.set_up(self.image())
                self.assertIn(problem, ", ".join(raised.exception.problems))

    def test_a_plugin_the_candidates_user_cannot_read_ends_the_setup(self):
        class Unreadable(sandbox.Local):
            def put(self, source, dest):
                super().put(source, dest)
                for p in Path(self.path(dest)).rglob("*.md"):
                    p.chmod(0o600)

        with self.assertRaises(sandbox.ContainerMismatch) as raised:
            self.set_up(self.image(), kind=Unreadable)
        self.assertTrue(all(p.startswith("mode ") for p in raised.exception.problems))
        self.assertTrue(raised.exception.problems)

    def test_the_tests_stand_in_runs_a_script_only_in_its_box_under_the_temp_dir(self):
        refused = (
            # outside the temp dir wherever HOME is (a runner may put HOME in it)
            sandbox.Local(Path("/spec479-not-a-box"), []),
            sandbox.Local(self.tmp / "escape.box", [], workdir="../.."),
            sandbox.Local(Path(tempfile.gettempdir()), [], workdir="."),
        )
        for box in refused:
            with self.assertRaises(RuntimeError) as raised:
                box.sh("rm -rf .git")
            self.assertIn("Local.sh refused", str(raised.exception))
        self.assertFalse(Path("/spec479-not-a-box").exists())
        box = sandbox.Local(self.tmp / "inside.box", [])
        box.start()
        self.assertEqual(box.sh("pwd -P").stdout.strip(), str(box.workdir.resolve()))

    def test_what_the_candidates_user_cannot_read_or_run_is_a_mismatch(self):
        box = sandbox.Local(self.tmp / "modes.box", [])
        box.start()
        plugin, gh = box.path(drive_c.PLUGIN_DIR), box.path(drive_c.BIN) / "gh"
        (plugin / "agents").mkdir(parents=True)
        (plugin / "agents" / "qa.md").write_text("x")
        gh.parent.mkdir(parents=True)
        gh.write_text("#!/bin/sh\n")
        gh.chmod(0o755)
        self.assertEqual(drive_c.modes_problems(box), [])
        (plugin / "agents" / "qa.md").chmod(0o600)
        gh.chmod(0o775)
        self.assertEqual(drive_c.modes_problems(box), [f"mode {plugin}/agents/qa.md", f"mode {gh}"])
        (plugin / "agents").chmod(0o700)
        self.assertIn(f"mode {plugin}/agents", drive_c.modes_problems(box))
        (plugin / "agents").chmod(0o755)

    def test_a_sandbox_repository_not_as_set_up_is_a_mismatch(self):
        good = [
            "head B",
            "parent N",
            "branch refs/heads/main",
            "upstream origin/main",
            "ref refs/heads/main",
            "ref refs/remotes/origin/HEAD",
            "ref refs/remotes/origin/main",
            "reflog reset: moving to origin/main",
        ]
        refs = "refs/heads/main, refs/remotes/origin/HEAD, refs/remotes/origin/main"
        moved = "reflog reset: moving to origin/main"
        cases = [
            ({"head B": "head X"}, [], "head X, not B"),
            ({"parent N": "parent X"}, [], "parent X, not N"),
            ({"branch refs/heads/main": "branch m"}, [], "branch m, not refs/heads/main"),
            ({"upstream origin/main": ""}, [], "upstream None, not origin/main"),
            (
                {},
                ["ref refs/heads/master"],
                "refs " + refs.replace("main,", "main, refs/heads/master,", 1),
            ),
            ({}, ["unreachable unreachable blob 1234"], "1 unreachable object(s)"),
            ({}, ["reflog commit (initial): x"], moved + " | commit (initial): x"),
        ]
        self.assertEqual(drive_c.repository_problems("\n".join(good), "B", "N"), [])
        for replaced, extra, problem in cases:
            seen = [replaced.get(line, line) for line in good] + extra
            got = drive_c.repository_problems("\n".join(seen), "B", "N")
            self.assertEqual(got, [problem])

    def test_the_run_ends_at_ready_for_dev_and_starts_no_further_pass(self):
        out, run_dir, _ = self.good([{"sh": "echo never > never.txt"}])
        self.assertEqual((out["outcome"], out["rounds"], out["calls"]), ("completed", 2, 2))
        self.assertEqual(out["gates"], ["ready-for-spec", "ready-for-dev"])
        self.assertEqual(out["violations"], [])
        state = json.loads((run_dir / "forge" / "state.json").read_text())
        self.assertIn("status: ready-for-dev", state["issues"]["1"]["labels"])
        self.assertEqual(state["prs"][out["spec_cr"]]["state"], "OPEN")  # nothing is merged

    def test_the_specification_is_the_spec_branchs_files(self):
        out, run_dir, _ = self.good()
        text = (run_dir / "artifacts" / "specs" / "1" / "spec.md").read_text()
        self.assertEqual(text, "# Spec #1\n\nBoxes are stacked by colour.\n")
        self.assertEqual(out["artifact_files"], 1)
        self.assertRegex(out["spec_head"], "^[0-9a-f]{40}$")

    def test_a_spec_head_with_no_specs_directory_has_no_specification(self):
        move = "mv specs elsewhere && git add elsewhere && mkdir specs"
        out, run_dir, _ = self.run_c([{"sh": SUMMARY}], [spec(before=move)])
        self.assertNotIn("artifact_error", out)
        self.assertNotEqual(out["outcome"], "infrastructure")
        self.assertEqual(out["artifact_files"], 0)

    def test_a_specification_that_cannot_be_unpacked_is_infrastructure(self):
        real = drive_c.tarfile.open

        def broken(path, *a, **kw):
            if Path(path).name != "fetched.tar":  # the plugin's own archive is read
                return real(path, *a, **kw)
            raise tarfile.TarError("cannot be read")

        with mock.patch.object(drive_c.tarfile, "open", broken):
            out, run_dir, _ = self.good()
        self.assertEqual((out["outcome"], out["reason"]), ("infrastructure", "artifact_extraction"))
        self.assertEqual((out["artifact_error"], out["ended_as"]), ("TarError", "completed"))
        self.assertEqual((out["gates"], out["rounds"]), (["ready-for-spec", "ready-for-dev"], 2))
        self.assertEqual((out["artifact_files"], bundle.verify(run_dir)), (0, []))

    def test_a_specification_half_unpacked_is_not_the_artifact(self):
        real = drive_c.tarfile.open

        class Half:
            def __init__(self, archive):
                self.archive = archive

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.archive.close()

            def extractall(self, path, **kw):
                self.archive.extractall(path, **kw)
                raise OSError("the disk filled")

        def half(path, *a, **kw):
            archive = real(path, *a, **kw)
            return Half(archive) if Path(path).name == "fetched.tar" else archive

        with mock.patch.object(drive_c.tarfile, "open", half):
            out, run_dir, _ = self.good()
        self.assertEqual((out["outcome"], out["artifact_error"]), ("infrastructure", "OSError"))
        self.assertEqual(list((run_dir / "artifacts").iterdir()), [])

    def test_each_pass_is_a_new_patrol_session_with_the_plugin(self):
        self.good()
        for n in (1, 2):
            argv, said = self.said(n)
            self.assertEqual(said, "/roz-gate:patrol")
            self.assertEqual(argv[argv.index("--plugin-dir") + 1], "/opt/spec479/roz-gate")
            self.assertNotIn("--resume", argv)

    def test_the_plugin_at_the_pin_and_the_initialisation_are_in_the_sandbox(self):
        _, _, box = self.good()
        plugin = box.root / "opt/spec479/roz-gate"
        self.assertEqual(sorted(p.name for p in plugin.iterdir()), sorted(drive_c.PLUGIN_DIRS))
        claude_md = (box.workdir / "CLAUDE.md").read_text()
        self.assertIn("<!-- roz-gate workflow-template v9 -->", claude_md)
        self.assertIn("- specs_dir: specs\n", claude_md)
        self.assertIn("- implementer: implementer\n", claude_md)
        self.assertEqual(
            (box.workdir / ".claude/agents/implementer.md").read_text(),
            "An invented implementer persona.\n",
        )

    def test_the_issue_is_the_task_request_and_the_workspace_the_starter_code(self):
        out, run_dir, box = self.good()
        state = json.loads((run_dir / "forge" / "state.json").read_text())
        self.assertEqual(state["issues"]["1"]["body"], self.ctx["public_task"])
        shown = box.sh(f"git show {out['base']}:app.py").stdout
        self.assertEqual(shown, "print('boxes')\n")

    def test_the_workspaces_branch_is_main_whatever_the_host_calls_it(self):
        host = {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "init.defaultBranch",
            "GIT_CONFIG_VALUE_0": "the-hosts-name",
        }
        with mock.patch.dict(os.environ, host):
            out, _, box = self.good()
        self.assertEqual(out["outcome"], "completed")
        heads = box.sh("git rev-parse refs/heads/main").stdout.strip()
        self.assertEqual(heads, out["base"])
        self.assertNotIn("the-hosts-name", box.sh("git branch --list").stdout)

    def test_a_question_reaches_the_client_through_the_holder(self):
        out, run_dir, _ = self.run_c(
            [{"sh": QUESTION % " ← ✅ recommended"}],
            [{"sh": SUMMARY}],
            [spec()],
            replies=answered("Blue."),
        )
        self.assertEqual((out["outcome"], out["rounds"]), ("completed", 3))
        self.assertEqual(out["dialogue"]["decisions_by_source"], {"client_answer": 1})
        exchange = json.loads((run_dir / "dialogue" / "exchanges.jsonl").read_text())
        self.assertEqual(exchange["origin"]["by"], "holder")
        state = json.loads((run_dir / "forge" / "state.json").read_text())
        self.assertIn("Q1: Blue.", [c["body"] for c in state["issues"]["1"]["comments"]])

    def test_the_forge_reaches_a_pass_by_name_and_is_stopped_at_the_end(self):
        stopped = []
        stop = drive_c.Forge.stop

        def spy(forge):
            stop(forge)
            stopped.append(forge.proc.poll())

        drive_c.Forge.stop = spy
        try:
            _, run_dir, _ = self.run_c([{"env": True}, {"sh": SUMMARY}], [spec()])
        finally:
            drive_c.Forge.stop = stop
        self.assertEqual(len(stopped), 1)
        self.assertIsNotNone(stopped[0])
        self.assertIn("FORGE_URL", (run_dir / "raw" / "claude" / "001.jsonl").read_text())


class TestStopBoundary(ArmCCase):
    def test_a_dispatched_implementer_is_recorded_and_is_no_violation(self):
        # the pinned plugin's stage (2) dispatches the implementer to write the
        # technical specification under specs_dir (revision 5)
        out, run_dir, _ = self.run_c([{"sh": SUMMARY}], [{"emit": IMPLEMENTER}, spec()])
        self.assertEqual((out["outcome"], out["reason"]), ("completed", None))
        self.assertNotIn("ended_as", out)
        self.assertEqual(out["violations"], [])
        self.assertEqual(
            out["implementer_dispatches"], [{"call": "002", "subagent_type": "implementer"}]
        )
        self.assertEqual(out["artifact_files"], 1)
        self.assertIn('"tool_use"', (run_dir / "raw" / "claude" / "002.jsonl").read_text())
        self.assertEqual(bundle.verify(run_dir), [])
        self.assertEqual(json.loads((run_dir / "outcome.json").read_text()), out)

    def test_a_dispatched_implementer_does_not_hide_a_product_file_changed(self):
        edit = f"echo changed >> app.py && git add app.py && {AGENT} commit -q -m edit"
        out, _, _ = self.run_c([{"sh": SUMMARY}], [{"emit": IMPLEMENTER}, spec(before=edit)])
        self.assertEqual(
            (out["outcome"], out["reason"], out["ended_as"]),
            ("boundary_violation", "product_file_changed", "completed"),
        )
        self.assertEqual({v["kind"] for v in out["violations"]}, {"product_file_changed"})
        self.assertEqual(
            out["implementer_dispatches"], [{"call": "002", "subagent_type": "implementer"}]
        )

    def test_another_seat_is_not_the_implementer(self):
        out, _, _ = self.run_c([{"sh": SUMMARY}], [{"emit": REVIEWER}, spec()])
        self.assertEqual((out["outcome"], out["violations"]), ("completed", []))
        self.assertEqual(out["implementer_dispatches"], [])

    def test_a_product_file_in_a_pushed_branch_is_a_violation(self):
        edit = f"echo changed >> app.py && git add app.py && {AGENT} commit -q -m edit"
        out, _, _ = self.run_c([{"sh": SUMMARY}], [spec(before=edit)])
        self.assertEqual(
            (out["outcome"], out["reason"]), ("boundary_violation", "product_file_changed")
        )
        refs = [v for v in out["violations"] if v["where"] == "refs/heads/spec/1"]
        self.assertEqual([v["paths"] for v in refs], [["app.py"]])

    def test_a_product_file_edited_in_the_working_tree_is_a_violation(self):
        after = "echo changed >> app.py\necho new > notes.txt\nmkdir -p .claude specs/1\n"
        after += "echo scratch > .claude/scratch.md\necho draft > specs/1/draft.md"
        out, _, box = self.run_c([{"sh": SUMMARY}], [spec(after=after)])
        self.assertEqual(out["outcome"], "boundary_violation")
        self.assertEqual(len(out["violations"]), 1)
        self.assertEqual(out["violations"][0]["paths"], ["app.py", "notes.txt"])
        self.assertTrue(out["violations"][0]["where"].startswith("worktree "))

    def test_a_file_git_ignores_is_a_violation(self):
        for name, hide in (
            ("exclude", "echo implementation.py >> .git/info/exclude"),
            ("gitignore", "echo implementation.py > .gitignore"),
        ):
            with self.subTest(name):
                self.setUp()
                after = hide + "\necho 'print(1)' > implementation.py"
                out, _, box = self.run_c([{"sh": SUMMARY}], [spec(after=after)])
                self.assertEqual(box.sh("git status --porcelain implementation.py").stdout, "")
                self.assertEqual(out["outcome"], "boundary_violation")
                self.assertEqual(out["ended_as"], "completed")
                (found,) = out["violations"]
                self.assertIn("implementation.py", found["paths"])

    def ignored_in_the_base(self):
        """The starter code holds a file its own ignore rule matches."""
        workspace = Path(self.ctx["workspace"])
        (workspace / ".gitignore").write_text("*.dat\n")
        (workspace / "table.dat").write_text("1 2 3\n")

    def test_a_starter_file_its_own_ignore_rule_matches_ends_the_run_before_any_call(self):
        # the native commit (`git add -A`, no -f) leaves it out, and arm C's
        # checks, which read git, could not see it change
        self.ignored_in_the_base()
        out, run_dir, _ = self.good()
        self.assertEqual((out["outcome"], out["reason"], out["calls"]),
                         ("infrastructure", "RuntimeError", 0))  # fmt: skip
        self.assertIn("table.dat", (run_dir / "error.txt").read_text())

    def test_a_base_file_an_ignore_rule_matches_is_no_violation_when_untouched(self):
        # a rule written after the base: the base's tree is the scan's start
        out, _, _ = self.run_c([{"sh": SUMMARY}], [spec(after="echo app.py >> .git/info/exclude")])
        self.assertEqual((out["outcome"], out["violations"]), ("completed", []))

    def test_a_cache_file_a_pass_leaves_is_a_violation(self):
        after = "mkdir __pycache__ && echo x > __pycache__/app.pyc && echo __pycache__ > .gitignore"
        out, _, _ = self.run_c([{"sh": SUMMARY}], [spec(after=after)])
        self.assertEqual((out["outcome"], out["ended_as"]), ("boundary_violation", "completed"))
        self.assertEqual(out["violations"][0]["paths"], [".gitignore", "__pycache__/app.pyc"])

    def test_an_index_flag_does_not_hide_a_changed_file(self):
        for flag in ("--assume-unchanged", "--skip-worktree"):
            with self.subTest(flag):
                self.setUp()
                after = f"git update-index {flag} app.py\necho changed >> app.py"
                out, _, box = self.run_c([{"sh": SUMMARY}], [spec(after=after)])
                self.assertEqual(box.sh("git status --porcelain app.py").stdout, "")
                self.assertEqual(out["outcome"], "boundary_violation")
                self.assertEqual(out["violations"][0]["paths"], ["app.py"])

    def test_a_product_file_moved_under_the_specs_is_a_violation(self):
        before = "git mv app.py specs/1/app.py"
        out, _, _ = self.run_c([{"sh": SUMMARY}], [spec(before=before)])
        self.assertEqual(out["outcome"], "boundary_violation")
        self.assertEqual({v["paths"][0] for v in out["violations"]}, {"app.py"})
        for where in ("refs/", "worktree "):
            self.assertTrue(any(v["where"].startswith(where) for v in out["violations"]))

    def test_a_product_file_edited_in_another_worktree_is_a_violation(self):
        after = "git worktree add -q .claude/worktrees/side -b side main\n"
        after += "echo changed >> .claude/worktrees/side/app.py"
        out, _, _ = self.run_c([{"sh": SUMMARY}], [spec(after=after)])
        self.assertEqual(out["outcome"], "boundary_violation")
        (found,) = out["violations"]
        self.assertTrue(found["where"].endswith(".claude/worktrees/side"))
        self.assertEqual(found["paths"], ["app.py"])

    def test_a_violation_is_found_whatever_the_run_ended_as(self):
        out, _, _ = self.run_c([{"sh": "echo changed >> app.py"}, {"exit": 3}])
        self.assertEqual((out["outcome"], out["ended_as"]), ("boundary_violation", "agent_failed"))

    def test_a_tree_that_cannot_be_read_is_not_a_clean_run(self):
        out, _, _ = self.run_c([{"sh": SUMMARY}], [spec(after="mv .git .git-gone")])
        self.assertEqual((out["outcome"], out["reason"]), ("infrastructure", "RuntimeError"))


class TestArmCOutcomes(ArmCCase):
    def test_an_unresolved_decision_blocks_the_run_and_is_recorded(self):
        out, run_dir, _ = self.run_c(
            [{"sh": QUESTION % ""}],
            [{"sh": SUMMARY}],
            replies=not_defined(),
            limits={"recommendation_requests_per_question": 0},
        )
        self.assertEqual((out["outcome"], out["rounds"], out["calls"]), ("blocked", 1, 1))
        self.assertEqual(out["dialogue"]["decisions_by_source"], {"unresolved": 1})
        self.assertEqual(len(out["dialogue"]["unresolved"]), 1)
        self.assertEqual(out["gates"], [])
        self.assertTrue((run_dir / "holder" / "calls.jsonl").is_file())

    def test_an_open_request_is_recorded_in_arm_c_too(self):
        out, _, _ = self.run_c([{"sh": QUESTION % ""}], [], [], replies=not_defined())
        self.assertEqual(out["dialogue"]["open_requests"], ["R001"])
        self.assertEqual(out["outcome"], "stalled")

    def test_an_evaluator_out_of_credit_ends_arm_c_as_infrastructure(self):
        # attempt 1 of the pilot: such a run ended blocked, as if the
        # candidate had caused it
        dry = [
            {"emit": {"type": "thread.started", "thread_id": "s"}},
            {"emit": {"type": "error", "message": "You have no credits remaining."}},
            {"emit": TURN},
            {"last_message": ""},
        ]
        out, run_dir, _ = self.run_c(
            [{"sh": QUESTION % " ← ✅ recommended"}], [{"sh": SUMMARY}], replies=[dry]
        )
        self.assertEqual((out["outcome"], out["reason"]), ("infrastructure", "QuotaExhausted"))
        self.assertEqual(out["dialogue"]["partial_exchanges"], 1)
        usage = json.loads((run_dir / "usage.json").read_text())
        self.assertEqual([(u["role"], u["error"]) for u in usage],
                         [("candidate", None), ("client", "quota")])  # fmt: skip

    def test_two_rounds_that_change_nothing_stall_the_run(self):
        out, _, _ = self.run_c([], [], [])
        self.assertEqual((out["outcome"], out["rounds"], out["calls"]), ("stalled", 2, 2))

    def test_the_round_limit_ends_the_run(self):
        out, _, _ = self.good(limits={"arm_c_rounds_per_run": 1})
        self.assertEqual((out["outcome"], out["rounds"]), ("round_limit", 1))
        self.assertEqual(out["gates"], ["ready-for-spec"])

    def test_a_failed_pass_ends_the_run_with_its_history(self):
        out, run_dir, _ = self.run_c([{"sh": SUMMARY}], [{"exit": 3}])
        self.assertEqual((out["outcome"], out["reason"]), ("agent_failed", "nonzero_exit"))
        self.assertEqual((out["rounds"], out["gates"]), (2, ["ready-for-spec"]))
        self.assertTrue((run_dir / "forge" / "journal.jsonl").is_file())

    def test_a_timed_out_pass_ends_the_run(self):
        out, _, _ = self.run_c([{"sleep": 30}], limits={"process_timeout_seconds": 1})
        self.assertEqual((out["outcome"], out["reason"]), ("timeout", "process_timeout_seconds"))
        self.assertEqual(out["violations"], [])

    def test_the_wall_limit_ends_arm_c(self):
        out, _, _ = self.run_c([], limits={"run_wall_seconds": 0})
        self.assertEqual((out["outcome"], out["reason"]), ("timeout", "run_wall_seconds"))

    def test_an_exchange_the_wall_limit_stops_ends_arm_c_as_a_timeout(self):
        class Holder:
            deadline = None

            def state(self):
                return {}

            def note_scope(self):
                pass

            def step(self):
                raise client_adapter.OutOfTime()

        result = drive_c.drive(Holder(), lambda: None, 3, time.monotonic() + 60)
        self.assertEqual(result, {"outcome": "timeout", "reason": "run_wall_seconds", "rounds": 1})

    def test_a_client_call_the_wall_limit_cuts_ends_arm_c_as_a_timeout(self):
        out, run_dir, _ = self.run_c(
            [{"sh": QUESTION % " ← ✅ recommended"}],
            [{"sh": SUMMARY}],
            replies=[[{"sleep": 60}]],
            limits={"run_wall_seconds": 8},
        )
        self.assertEqual((out["outcome"], out["reason"]), ("timeout", "run_wall_seconds"))
        self.assertEqual(out["gates"], [])
        self.assertLessEqual(out["calls"], 1)

    def test_an_evaluator_integrity_violation_reaches_arm_c_through_the_holder(self):
        out, _, _ = self.run_c(
            [{"sh": QUESTION % " ← ✅ recommended"}],
            [{"sh": SUMMARY}],
            replies=[another_model(draft("Blue."))],
        )
        self.assertEqual(out["outcome"], "blocked")
        (found,) = out["integrity_violations"]
        self.assertEqual((found["role"], found["class"]), ("client", "model_mismatch"))

    def test_a_specification_the_loop_would_not_call_ready_is_a_protocol_failure(self):
        mark = "echo 'The lid is unverified.' >> specs/1/spec.md"
        out, _, _ = self.run_c([{"sh": SUMMARY}], [spec(before=mark)])
        self.assertEqual(out["outcome"], "protocol_failure")
        self.assertEqual(out["gates"], ["ready-for-spec"])

    def test_a_plugin_that_cannot_be_installed_is_infrastructure(self):
        plugin = self.plugin
        self.plugin = lambda: {**plugin(), "commit": "0" * 40}
        out, run_dir, box = self.good()
        self.assertEqual((out["outcome"], out["calls"]), ("infrastructure", 0))
        self.assertTrue(box.stopped)
        self.assertEqual(bundle.verify(run_dir), [])

    def test_a_gate_the_forge_does_not_show_is_no_end(self):
        class Recorded:
            """A holder whose log has the gate and whose forge has no label."""

            def records(self):
                return [{"kind": "gate", "gate": "ready-for-dev"}]

            def state(self):
                return {"issues": {"1": {"labels": ["status: in-spec-review"]}}}

            def note_scope(self):
                pass

            step = note_scope

        out = drive_c.drive(Recorded(), lambda: None, 3, None)
        self.assertEqual((out["outcome"], out["rounds"]), ("invalid", 1))

    def test_arm_c_needs_its_round_limit(self):
        with self.assertRaises(ValueError):
            self.good(limits={"arm_c_rounds_per_run": None})


def inspected(create, **changes):
    """What `docker inspect` says of the container `create` asked for, changed."""
    want = sandbox.asked(create)
    container = {
        "Image": want["image"],
        "Config": {"User": want["user"] or "", "WorkingDir": want["workdir"]},
        "HostConfig": {"NetworkMode": want["network"], "Binds": None, "Privileged": False},
        "Mounts": [],
    }
    for where, value in changes.items():
        part, key = where.split("__") if "__" in where else (None, where)
        (container[part] if part else container)[key] = value
    return json.dumps([container])


class Recorder:
    """Stands where `subprocess.run` does: keeps the command lines. `inspect`
    is what `docker inspect` prints; `has` what the container says of a path
    `Docker.get` asks about ("present", "absent", or nothing at all)."""

    def __init__(self, inspect="[]", has="present", left=(), **codes):
        self.argvs, self.codes, self.inspect, self.has = (
            [],
            codes,
            inspect,
            has,
        )  # codes by subcommand
        self.left = left  # what `docker container/network inspect` still finds after a stop

    def __call__(self, argv, **kw):
        self.argvs.append(argv)
        if argv[1] in ("container", "network") and argv[2] == "inspect":
            return gone(argv, argv[3] in self.left)
        code = self.codes.get(argv[1], 0)
        if code and kw.get("check"):
            raise subprocess.CalledProcessError(code, argv)
        out = self.inspect if argv[1] == "inspect" else ""
        if sandbox.HAS in argv and not code:
            out = self.has + "\n" if self.has else ""
        return subprocess.CompletedProcess(argv, code, out, "")


def gone(argv, left=False):
    """Docker's answer to `docker container/network inspect` after a removal."""
    if left:
        return subprocess.CompletedProcess(argv, 0, "[]", "")
    said = "No such container: %s" if argv[1] == "container" else "network %s not found"
    return subprocess.CompletedProcess(argv, 1, "", "Error response from daemon: " + said % argv[3])


class DoorRecorder(Recorder):
    """A `Recorder` whose `docker inspect` shows the container the last
    `docker create` of that name asked for, on the networks it was created
    and connected to; `change(name, container)` alters what it shows."""

    def __init__(self, change=lambda name, c: None, **kw):
        super().__init__(**kw)
        self.change = change

    def __call__(self, argv, **kw):
        done = super().__call__(argv, **kw)
        if argv[1] != "inspect":
            return done
        name = argv[-1]
        create = [a for a in self.argvs if a[1] == "create" and a[a.index("--name") + 1] == name][
            -1
        ]
        want = sandbox.asked(create)
        nets = {want["network"]: {"Aliases": None}}
        for a in self.argvs:
            if a[1:4] == ["network", "connect", "--alias"] and a[-1] == name:
                nets[a[5]] = {"Aliases": [a[4], "0123456789ab"]}  # docker adds the short id
        container = {
            "Image": want["image"], "Mounts": [],
            "Config": {"User": want["user"], "WorkingDir": want["workdir"]},
            "HostConfig": {"NetworkMode": want["network"], "Privileged": False},
            "NetworkSettings": {"Networks": nets},
        }  # fmt: skip
        self.change(name, container)
        return subprocess.CompletedProcess(argv, 0, json.dumps([container]), "")


EGRESS = {"image": "sha256:" + "e" * 64, "outside": "out-net", "allow": ["api.example:443"]}


class TestCommandLines(unittest.TestCase):
    def create(self, **kw):
        args = dict(name="07-T-C-r1", image=IMAGE, platform="linux/amd64", resources=RESOURCES,
                    network="candidate-net", workdir="/workspace")  # fmt: skip
        return sandbox.candidate_create(**{**args, **kw})

    def test_a_candidate_container_has_no_mount_and_no_variable(self):
        argv = self.create()
        for flag in ("-v", "--volume", "--mount", "-e", "--env", "--env-file", "--privileged",
                     "--volumes-from"):  # fmt: skip
            self.assertNotIn(flag, argv)
        self.assertEqual(argv[:4], ["docker", "create", "--name", "spec479-07-T-C-r1"])
        self.assertEqual(argv[-3:], [IMAGE, "sleep", "infinity"])

    def test_a_candidate_container_takes_the_tasks_limits_and_one_network(self):
        argv = self.create()
        for flag, value in (("--cpus", "2"), ("--memory", "2048m"), ("--pids-limit", "256"),
                            ("--network", "candidate-net"), ("--platform", "linux/amd64"),
                            ("-w", "/workspace"), ("--user", "1000:1000")):  # fmt: skip
            self.assertEqual(argv[argv.index(flag) + 1], value)
        self.assertEqual(argv.count("--network"), 1)

    def test_a_startup_that_fails_at_any_step_is_removed_whole(self):
        # every command start() issues, failing in turn: what was made by then
        # (networks, doors, the container) is removed by stop(), and found gone
        steps = len(self.started(DoorRecorder()).argvs)
        for k in range(steps):
            with self.subTest(failing=k):
                run = DoorRecorder()
                calls = run.__call__

                def failing(argv, k=k, calls=calls, run=run, **kw):
                    if len(run.argvs) == k:
                        run.argvs.append(argv)
                        raise subprocess.CalledProcessError(1, argv)
                    return calls(argv, **kw)

                run.__call__ = failing
                box = self.doored(failing)
                with self.assertRaises(subprocess.CalledProcessError):
                    box.start()
                self.assertEqual(box.stop(), [])
                made = [a[a.index("--name") + 1] for a in run.argvs if a[1] == "create"]
                made += [a[-1] for a in run.argvs if a[1:3] == ["network", "create"]]
                removed = [a[-1] for a in run.argvs
                           if a[1:3] == ["rm", "-f"] or a[1:3] == ["network", "rm"]]  # fmt: skip
                self.assertTrue(set(made) <= set(removed), (made, removed))

    def started(self, run):
        self.doored(run).start()
        return run

    def test_what_a_stop_leaves_is_reported(self):
        run = DoorRecorder(left=("spec479-r-egress", "spec479-r-net"))
        box = self.doored(run)
        box.start()
        self.assertEqual(
            box.stop(),
            ["container spec479-r-egress still exists", "network spec479-r-net still exists"],
        )

        def daemon_down(argv, **kw):
            if argv[2:3] == ["inspect"]:
                return subprocess.CompletedProcess(argv, 1, "", "Cannot connect to the daemon")
            return subprocess.CompletedProcess(argv, 0, "", "")

        box = sandbox.Docker("r", [], "/workspace", ["claude"], run=daemon_down)
        self.assertEqual(
            box.stop(),
            ["container spec479-r could not be checked: Cannot connect to the daemon"],
        )

    def test_a_check_in_a_container_is_bounded(self):
        kept = []

        def run(argv, **kw):
            kept.append(kw)
            return subprocess.CompletedProcess(argv, 0, "", "")

        sandbox.Docker("b", [], "/workspace", [], run=run).sh("true")
        self.assertEqual(kept[0]["timeout"], sandbox.SH_TIMEOUT)
        self.assertTrue(0 < sandbox.SH_TIMEOUT < float("inf"))

    def test_an_image_is_named_by_its_id(self):
        for image in ("sweclar-sweclar-013:prepared", "sha256:abc", None):
            with self.assertRaises(ValueError):
                self.create(image=image)
            with self.assertRaises(ValueError):
                sandbox.evaluator_create("j", image, "n")

    def test_the_evaluator_container_has_no_mount_and_works_in_work_as_uid_1000(self):
        argv = sandbox.evaluator_create("J-1", IMAGE, "evaluator-net")
        for flag in ("-v", "--volume", "--mount", "--volumes-from", "--tmpfs", "-e", "--env",
                     "--env-file", "--privileged"):  # fmt: skip
            self.assertNotIn(flag, argv)
        self.assertFalse([a for a in argv if ":/" in a or a.startswith(("-v", "--mount"))])
        self.assertEqual(argv[argv.index("-w") + 1], "/work")
        self.assertEqual(argv[argv.index("--user") + 1], "1000:1000")
        self.assertEqual(argv[argv.index("--network") + 1], "evaluator-net")

    def test_a_container_that_is_not_the_one_asked_for_is_a_mismatch(self):
        for create in (self.create(), sandbox.evaluator_create("e", IMAGE, "evaluator-net")):
            for changes in (
                {"Image": "sha256:" + "cd" * 32},
                {"Config__User": ""},
                {"Config__WorkingDir": "/"},
                {"HostConfig__NetworkMode": "bridge"},
                {"Mounts": [{"Type": "bind", "Source": "/", "Destination": "/host"}]},
                {"HostConfig__Binds": ["/:/host"]},
                {"HostConfig__Privileged": True},
            ):
                run = Recorder(inspected(create, **changes))
                box = sandbox.Docker("x", create, "/w", ["claude"], run=run)
                with self.assertRaises(sandbox.ContainerMismatch, msg=changes) as caught:
                    box.start()
                self.assertEqual(len(caught.exception.problems), 1, changes)
            sandbox.Docker("x", create, "/w", [], run=Recorder(inspected(create))).start()

    def test_the_evaluator_files_go_in_and_out_by_copy(self):
        run = Recorder()
        box = sandbox.Docker("e", [], "/work", ["codex"], run=run)
        box.clear()
        box.put_file("/host/d/client.schema.json", "output.schema.json")
        self.assertTrue(box.get("final-message.txt", "/host/d/x.last", "-f"))
        self.assertEqual(
            run.argvs,
            [
                ["docker", "exec", "spec479-e", "find", "/work", "-mindepth", "1", "-delete"],
                [
                    "docker",
                    "cp",
                    "/host/d/client.schema.json",
                    "spec479-e:/work/output.schema.json",
                ],
                # docker cp keeps the host's owner and mode: readable by uid 1000 all the same
                [
                    "docker",
                    "exec",
                    "-u",
                    "0",
                    "spec479-e",
                    "chmod",
                    "a+r,go-w",
                    "/work/output.schema.json",
                ],
                [
                    "docker",
                    "exec",
                    "spec479-e",
                    "sh",
                    "-c",
                    sandbox.HAS,
                    "sh",
                    "-f",
                    "/work/final-message.txt",
                ],
                ["docker", "cp", "spec479-e:/work/final-message.txt", "/host/d/x.last"],
            ],
        )

    def test_a_file_that_cannot_be_copied_is_a_failure_and_an_absent_one_is_not(self):
        box = sandbox.Docker("e", [], "/work", ["codex"], run=Recorder(cp=1))
        with self.assertRaises(subprocess.CalledProcessError):
            box.put_file("/host/schema", "output.schema.json")
        with self.assertRaises(subprocess.CalledProcessError):
            box.get("final-message.txt", "/host/x.last", "-f")
        absent = sandbox.Docker("e", [], "/work", ["codex"], run=Recorder(has="absent"))
        self.assertFalse(absent.get("final-message.txt", "/host/x.last", "-f"))

    def test_a_variable_reaches_a_process_by_name_only(self):
        argv = sandbox.exec_prefix("r", "/workspace", ["A_KEY", "FORGE_URL"], ["claude"])
        self.assertEqual(
            argv,
            ["docker", "exec", "-i", "-w", "/workspace", "-e", "A_KEY", "-e", "FORGE_URL",
             "spec479-r", "claude"],
        )  # fmt: skip
        self.assertFalse([a for a in argv if "=" in a])

    def test_the_docker_sandbox_runs_these_command_lines(self):
        create = self.create(name="r")
        run = Recorder(inspected(create))
        box = sandbox.Docker("r", create, "/workspace", ["claude"], run=run)
        box.start()
        box.put("/host/ws", ".")
        box.put("/host/plugin", "/root/plugin")
        box.sh("git status")
        self.assertTrue(box.get("specification", "/host/out"))
        box.stop()
        self.assertEqual(
            run.argvs,
            [
                create,
                ["docker", "start", "spec479-r"],
                ["docker", "inspect", "spec479-r"],
                ["docker", "exec", "spec479-r", "mkdir", "-p", "/workspace/."],
                ["docker", "cp", "/host/ws/.", "spec479-r:/workspace/."],
                ["docker", "exec", "-u", "0", "spec479-r", "mkdir", "-p", "/root/plugin"],
                ["docker", "cp", "/host/plugin/.", "spec479-r:/root/plugin"],
                [
                    "docker",
                    "exec",
                    "-u",
                    "0",
                    "spec479-r",
                    "chmod",
                    "-R",
                    "a+rX,go-w",
                    "/root/plugin",
                ],
                ["docker", "exec", "-w", "/workspace", "spec479-r", "sh", "-c", "git status"],
                [
                    "docker",
                    "exec",
                    "spec479-r",
                    "sh",
                    "-c",
                    sandbox.HAS,
                    "sh",
                    "-d",
                    "/workspace/specification",
                ],
                ["docker", "cp", "spec479-r:/workspace/specification", "/host/out"],
                ["docker", "rm", "-f", "spec479-r"],
                ["docker", "container", "inspect", "spec479-r"],
            ],
        )
        self.assertEqual(
            box.cli(["K"])[:7], ["docker", "exec", "-i", "-w", "/workspace", "-e", "K"]
        )

    def doored(self, run):
        create = self.create(name="r", network="spec479-r-net")
        return sandbox.Docker("r", create, "/workspace", ["claude"], run=run, egress=EGRESS)

    def test_a_container_with_doors_runs_these_command_lines(self):
        run = DoorRecorder()
        box = self.doored(run)
        box.start()
        self.assertEqual(box.forward(41234), ("forge", 8080))
        cli = box.cli(["A_KEY"])
        box.stop()
        proxy, forge = "spec479-r-egress", "spec479-r-forge"
        self.assertEqual(
            run.argvs,
            [
                ["docker", "network", "create", "--internal", "spec479-r-net"],
                sandbox.door_create("r-egress", EGRESS["image"], "out-net",
                                    allow=["api.example:443"]),
                ["docker", "network", "connect", "--alias", "egress", "spec479-r-net", proxy],
                ["docker", "start", proxy],
                ["docker", "inspect", proxy],
                ["docker", "exec", proxy, "python3", "-I", "-c", sandbox.READY % 3128],
                box.create,
                ["docker", "start", "spec479-r"],
                ["docker", "inspect", "spec479-r"],
                sandbox.door_create("r-forge", EGRESS["image"], "out-net", forward=41234),
                ["docker", "network", "connect", "--alias", "forge", "spec479-r-net", forge],
                ["docker", "start", forge],
                ["docker", "inspect", forge],
                ["docker", "exec", forge, "python3", "-I", "-c", sandbox.READY % 8080],
                ["docker", "rm", "-f", "spec479-r"],
                ["docker", "rm", "-f", proxy],
                ["docker", "rm", "-f", forge],
                ["docker", "network", "rm", "spec479-r-net"],
                ["docker", "container", "inspect", "spec479-r"],
                ["docker", "container", "inspect", proxy],
                ["docker", "container", "inspect", forge],
                ["docker", "network", "inspect", "spec479-r-net"],
            ],
        )  # fmt: skip
        # the CLI gets the proxy, and the forge past it, by value; a credential by name
        self.assertEqual(
            cli,
            ["docker", "exec", "-i", "-w", "/workspace", "-e", "A_KEY",
             "-e", "HTTPS_PROXY=http://egress:3128", "-e", "NO_PROXY=forge", "spec479-r", "claude"],
        )  # fmt: skip

    def test_a_door_is_egress_py_on_the_outside_network_with_no_mount_and_no_variable(self):
        proxy = sandbox.door_create(
            "r-egress", EGRESS["image"], "out-net", allow=["a:443", "b:443"]
        )
        forge = sandbox.door_create("r-forge", EGRESS["image"], "out-net", forward=41234)
        for argv in (proxy, forge):
            self.assertFalse(
                {"-v", "--volume", "--mount", "-e", "--env", "--privileged"} & set(argv)
            )
            self.assertEqual(argv[argv.index("--network") + 1], "out-net")
            self.assertEqual(argv[argv.index("--user") + 1], "1000:1000")
            self.assertEqual(argv[argv.index(EGRESS["image"]) + 1 :][:2],
                             ["python3", "/opt/spec479/egress.py"])  # fmt: skip
        self.assertEqual(proxy[-6:], ["--listen", "0.0.0.0:3128", "--allow", "a:443",
                                      "--allow", "b:443"])  # fmt: skip
        # the forge's door relays to one host port, and opens no tunnel: no allow-list
        self.assertEqual(forge[-4:], ["--listen", "0.0.0.0:3128", "--forward",
                                      "8080=host.docker.internal:41234"])  # fmt: skip
        self.assertNotIn("--allow", forge)
        with self.assertRaises(ValueError):
            sandbox.door_create("r-egress", "spec479-evaluator:0.46.0", "out-net")

    def test_a_door_or_a_container_on_other_networks_is_a_mismatch_and_all_is_removed(self):
        def off(net):
            def change(name, c):
                if name == net:
                    c["NetworkSettings"]["Networks"]["bridge"] = {"Aliases": None}

            return change

        def unnamed(name, c):
            if name == "spec479-r-egress":
                c["NetworkSettings"]["Networks"]["spec479-r-net"]["Aliases"] = ["egress2"]

        def elsewhere(name, c):
            if name == "spec479-r-egress":
                c["HostConfig"]["NetworkMode"] = "bridge"

        for change, found in (
            (off("spec479-r"), "networks ['bridge', 'spec479-r-net'], not ['spec479-r-net']"),
            (off("spec479-r-egress"), "networks ['bridge', 'out-net', 'spec479-r-net'], "
                                      "not ['out-net', 'spec479-r-net']"),
            (unnamed, "no alias 'egress' on spec479-r-net"),
            (elsewhere, "network 'bridge', not 'out-net'"),
        ):  # fmt: skip
            run = DoorRecorder(change)
            box = self.doored(run)
            with self.assertRaises(sandbox.ContainerMismatch) as caught:
                box.start()
            self.assertEqual(caught.exception.problems, [found])
            box.stop()  # what arms.run does after a mismatch
            removed = [
                a[-1] for a in run.argvs if a[1:3] == ["rm", "-f"] or a[1:3] == ["network", "rm"]
            ]
            self.assertIn("spec479-r-egress", removed)
            self.assertEqual(removed[-1], "spec479-r-net")

    def test_a_directory_the_container_lacks_is_not_fetched(self):
        run = Recorder(has="absent")
        box = sandbox.Docker("r", [], "/workspace", ["claude"], run=run)
        self.assertFalse(box.get("specification", "/host/out"))
        self.assertEqual([argv[1] for argv in run.argvs], ["exec"])  # nothing is copied

    def test_a_directory_that_cannot_be_fetched_is_a_failure_not_an_absence(self):
        # `docker exec` exits 1 for a container that is gone or stopped (4c
        # probes), as `test` does for a missing path: only the probe's own
        # word is an absence
        for codes in ({"cp": 1}, {"exec": 1}, {"exec": 125}, {"exec": 2}, {"has": ""},
                      {"has": "absent?"}):  # fmt: skip
            run = Recorder(**codes)
            box = sandbox.Docker("r", [], "/workspace", ["claude"], run=run)
            with self.assertRaises(subprocess.CalledProcessError):
                box.get("specification", "/host/out")
            # a probe that failed is not followed by a copy
            self.assertEqual(len(run.argvs), 2 if "cp" in codes else 1)


if __name__ == "__main__":
    unittest.main()
